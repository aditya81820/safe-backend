import asyncio
from asyncio.log import logger
import aioboto3
import json
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from src.database_models.rdbms_models.lab_group_manage import Lab, LLMChat, LLMChatMessage, LabMember, LabSummary
from src.database_models.rdbms_models.user import User
from src.database_models.rdbms_models.chat import ChatRole
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from queue import Queue
from http.client import HTTPException
from botocore.exceptions import BotoCoreError, ClientError
from src.env import settings
from src.services.token_service import TokenService
from uuid import uuid4

class LabChatController:
    def __init__(self, user_id: int, lab_id: int, db_session: AsyncSession):
        # Ensure proper type casting and validation
        try:
            self.user_id = int(user_id) if user_id is not None else None
            self.lab_id = int(lab_id) if lab_id is not None else None
            
            if self.user_id is None or self.lab_id is None:
                raise ValueError("user_id and lab_id must be valid integers")
        except (ValueError, TypeError) as e:
            raise ValueError(f"Invalid user_id or lab_id: {e}")
            
        self.db_session = db_session
        self.token_service = TokenService()
        self.queue = Queue()

    async def _check_lab_tokens(self, required_tokens: int = 1) -> Optional[Lab]:
        lab = await self.db_session.execute(select(Lab).filter(Lab.id == self.lab_id))
        lab = lab.scalars().first()
        if not lab:
            return None
        return lab

    async def _deduct_lab_tokens_and_log(self, lab, tokens_used: int):
        """
        Deduct tokens from lab balance and log transaction.
        Allows negative balance - lab can go into debt.
        """
        from src.database_models.rdbms_models.lab_group_manage import LabTokenTransaction, LabTokenTransactionType
        lab.token_left -= tokens_used
        transaction = LabTokenTransaction(
            lab_id=self.lab_id,
            user_id=self.user_id,
            transaction_type=LabTokenTransactionType.USAGE,
            amount=tokens_used,
            balance_after=lab.token_left
        )
        self.db_session.add(transaction)
        await self.db_session.commit()

    async def get_lab_chat_history(self, llmchat_id: int) -> List[Dict[str, str]]:
        
        stmt = (
            select(LLMChatMessage)
            .where(LLMChatMessage.chat_id == llmchat_id)
            .order_by(LLMChatMessage.created_at.asc())
        )
        result = await self.db_session.execute(stmt)
        results = result.scalars().all()
        return [{"role": msg.role, "content": msg.content} for msg in results]

    async def handle_prompt(self, prompt: str, session_id: str, stream_callback=None, model_id: str = "anthropic.claude-3-sonnet-20240229-v1:0") -> dict:
        """
        Handle prompt with streaming - now only supports a single model
        """
        # Ensure only one active LLMChat per lab
        llmchat = await self.db_session.execute(
            select(LLMChat).filter(LLMChat.lab_id == self.lab_id, LLMChat.is_active == True)
        )
        llmchat = llmchat.scalars().first()
        if not llmchat or llmchat.session_id != session_id:
            # Deactivate old session if exists
            if llmchat:
                llmchat.is_active = False
                await self.db_session.commit()
            # Create new session
            new_llmchat = LLMChat(
                lab_id=self.lab_id,
                session_id=session_id,
                created_by=self.user_id,
                is_active=True,
                title=f"Lab {self.lab_id} Session {datetime.utcnow().isoformat()}"
            )
            self.db_session.add(new_llmchat)
            await self.db_session.commit()
            await self.db_session.refresh(new_llmchat)
            llmchat = new_llmchat
        # Check lab tokens before processing
        lab = await self._check_lab_tokens()
        if not lab:
            return {"error": "Lab not found."}
        
        # Check if lab has negative token balance
        if lab.token_left < 0:
            return {"error": "Lab token balance is negative. Cannot process request."}
        # Add user message to LLMChatMessage
        user_msg = LLMChatMessage(
            chat_id=llmchat.id,
            user_id=self.user_id,
            content=prompt,
            role=ChatRole.USER,
            tokens_used=0
        )
        self.db_session.add(user_msg)
        await self.db_session.commit()
        
        # Fetch chat history for context
        history = await self.get_lab_chat_history(llmchat.id)
        
        # Call Bedrock with streaming (single model)
        ai_response = await self.call_bedrock_model_streaming(prompt, model_id, llmchat.id, history, stream_callback=stream_callback)
        
        # Deduct tokens and create transaction (allow negative balance)
        tokens_used = int(ai_response.get("tokens_used", 0))
        await self._deduct_lab_tokens_and_log(lab, tokens_used)
        # Add assistant message to LLMChatMessage
        assistant_msg = LLMChatMessage(
            chat_id=llmchat.id,
            user_id=self.user_id,
            content=ai_response["response"],
            role=ChatRole.ASSISTANT,
            tokens_used=tokens_used,
            model_id=model_id
        )
        self.db_session.add(assistant_msg)
        await self.db_session.commit()
        
        return {"response": ai_response, "session_id": session_id, "user_id": self.user_id, "history": history}

    async def call_bedrock_model_streaming(self, prompt: str, model_id: str, llmchat_id: int, history: List[dict], stream_callback=None) -> dict:
        """
        Handle different models appropriately - streaming for Claude, regular invoke for others
        """
        payload = self._build_payload_streaming(prompt, model_id, history)
        tokens_used = 0
        full_response = ""
        
        try:
            # Use the same AWS credentials logic as chat.py
            bedrock_kwargs = {
                "region_name": settings.AWS_REGION,
            }
            
            # Add explicit credentials only if running locally
            if settings.LOCAL == "true":
                bedrock_kwargs.update({
                    "aws_access_key_id": settings.AWS_ACCESS_KEY_ID,
                    "aws_secret_access_key": settings.AWS_SECRET_ACCESS_KEY
                })
            
            async with aioboto3.Session().client("bedrock-runtime", **bedrock_kwargs) as bedrock_runtime:
                
                # Use streaming only for Claude models
                if model_id.startswith("anthropic.claude"):
                    # Streaming for Claude models
                    response = await bedrock_runtime.invoke_model_with_response_stream(
                        modelId=model_id, 
                        body=json.dumps(payload)
                    )
                    
                    # Stream the response chunks
                    async for event in response.get("body"):
                        chunk = json.loads(event["chunk"]["bytes"].decode())
                        
                        # Handle different chunk types for Anthropic Claude
                        if chunk.get("type") == "content_block_delta":
                            delta = chunk.get("delta", {})
                            if delta.get("type") == "text_delta":
                                text_chunk = delta.get("text", "")
                                if text_chunk:
                                    full_response += text_chunk
                                    # Use stream_callback if provided
                                    if stream_callback:
                                        await stream_callback(text_chunk)
                        elif chunk.get("type") == "message_delta":
                            # Extract token usage from message_delta
                            usage = chunk.get("usage", {})
                            if usage:
                                tokens_used = usage.get("output_tokens", 0)
                        elif "content" in chunk:
                            # Fallback for other Claude response formats
                            for content_block in chunk["content"]:
                                if content_block["type"] == "text":
                                    text_chunk = content_block["text"]
                                    full_response += text_chunk
                                    if stream_callback:
                                        await stream_callback(text_chunk)
                else:
                    # Regular invoke for non-Claude models (Titan, etc.)
                    response = await bedrock_runtime.invoke_model(
                        modelId=model_id,
                        body=json.dumps(payload)
                    )
                    
                    response_body = await response["body"].read()
                    response_body = json.loads(response_body.decode("utf-8"))
                    full_response = self._extract_ai_response(response_body, model_id)
                    
                    # Get token usage from response headers (same as chat.py)
                    input_tokens = int(response["ResponseMetadata"]["HTTPHeaders"].get("x-amzn-bedrock-input-token-count", 0))
                    output_tokens = int(response["ResponseMetadata"]["HTTPHeaders"].get("x-amzn-bedrock-output-token-count", 0))
                    tokens_used = input_tokens + output_tokens
                    
                    # Send the complete response as a single chunk for non-streaming models
                    if full_response and stream_callback:
                        await stream_callback(full_response)
                
                # Optionally, you could call stream_callback with a completion signal here
                if stream_callback:
                    await stream_callback({
                    "type": "streaming_complete",
                    "model_id": model_id,
                    "tokens_used": tokens_used
                })
                return {"response": full_response, "tokens_used": str(tokens_used)}
        except (BotoCoreError, ClientError) as e:
            error_message = f"Error processing request with model {model_id}: {str(e)}"
            return {"response": error_message, "tokens_used": "0"}

    async def generate_ai_session_summary(self, session_id: int, model_id: str = "anthropic.claude-3-sonnet-20240229-v1:0") -> dict:
        """
        Generate an AI-powered summary of a specific lab session using LLM
        """
        try:
            # Get the specific session
            session_result = await self.db_session.execute(
                select(LLMChat).where(LLMChat.id == session_id, LLMChat.lab_id == self.lab_id)
            )
            session = session_result.scalar_one_or_none()
            
            if not session:
                return {"error": "Session not found or access denied"}
            
            # Get all messages for this session
            messages_result = await self.db_session.execute(
                select(LLMChatMessage)
                .options(selectinload(LLMChatMessage.user))
                .where(LLMChatMessage.chat_id == session_id)
                .order_by(LLMChatMessage.created_at.asc())
            )
            messages = messages_result.scalars().all()
            
            if not messages:
                return {"error": "No messages found in this session"}
            
            # Calculate metrics
            total_messages = len(messages)
            total_tokens = sum(msg.tokens_used or 0 for msg in messages)
            participants = list(set(msg.user.name for msg in messages if msg.user))
            
            # Calculate session duration
            session_duration = None
            if len(messages) >= 2:
                first_msg = messages[0]
                last_msg = messages[-1]
                duration = last_msg.created_at - first_msg.created_at
                session_duration = str(duration)
            
            # Build conversation context for AI summary
            conversation_context = self._build_conversation_context(messages)
            
            # Generate AI summary JSON using the specified model
            summary_json, summary_tokens_used = await self._generate_ai_summary(conversation_context, model_id)

            # Save LabSummary and deduct tokens
            lab = await self._check_lab_tokens()
            if not lab:
                return {"error": "Lab not found."}

            # Persist summary
            lab_summary = LabSummary(
                lab_id=self.lab_id,
                session_id=session_id,
                created_by=self.user_id,
                summary_json=summary_json,
                tokens_used=summary_tokens_used or 0
            )
            self.db_session.add(lab_summary)
            await self.db_session.commit()
            await self.db_session.refresh(lab_summary)

            # Deduct tokens from lab wallet and log transaction
            tokens_to_deduct = int(summary_tokens_used or 0)
            if tokens_to_deduct > 0:
                await self._deduct_lab_tokens_and_log(lab, tokens_to_deduct)
            
            return {
                "lab_id": self.lab_id,
                "session_id": session_id,
                "summary_json": summary_json,
                "summary_id": lab_summary.id,
                "total_messages": total_messages,
                "total_tokens_used": total_tokens,
                "participants": participants,
                "session_duration": session_duration,
                "created_at": session.created_at.isoformat() if session.created_at else None
            }
            
        except Exception as e:
            logger.error(f"Error generating AI session summary: {e}")
            return {"error": f"Failed to generate AI summary: {str(e)}"}

    def _build_conversation_context(self, messages: List[LLMChatMessage]) -> str:
        """
        Build a structured conversation context for AI summary generation
        """
        context_parts = []
        
        for i, msg in enumerate(messages, 1):
            role = msg.role.value if hasattr(msg.role, 'value') else str(msg.role)
            user_name = msg.user.name if msg.user else "Unknown User"
            timestamp = msg.created_at.strftime("%Y-%m-%d %H:%M:%S") if msg.created_at else "Unknown Time"
            
            context_parts.append(f"[Message {i} - {timestamp}]")
            context_parts.append(f"Role: {role}")
            context_parts.append(f"User: {user_name}")
            context_parts.append(f"Content: {msg.content}")
            if msg.tokens_used:
                context_parts.append(f"Tokens Used: {msg.tokens_used}")
            context_parts.append("")  # Empty line for separation
        
        return "\n".join(context_parts)

    async def _generate_ai_summary(self, conversation_context: str, model_id: str):
        """
        Generate AI-powered summary using the specified model and return (summary_json, tokens_used)
        """
        # Craft a comprehensive prompt for detailed summary generation
        summary_prompt = self._create_summary_prompt(conversation_context)
        
        try:
            # Use the existing Bedrock integration to generate summary
            payload = self._build_payload_streaming(summary_prompt, model_id, [])
            
            # Use the same AWS credentials logic
            bedrock_kwargs = {
                "region_name": settings.AWS_REGION,
            }
            
            if settings.LOCAL == "true":
                bedrock_kwargs.update({
                    "aws_access_key_id": settings.AWS_ACCESS_KEY_ID,
                    "aws_secret_access_key": settings.AWS_SECRET_ACCESS_KEY
                })
            
            async with aioboto3.Session().client("bedrock-runtime", **bedrock_kwargs) as bedrock_runtime:
                if model_id.startswith("anthropic.claude"):
                    # For Claude models, use streaming
                    response = await bedrock_runtime.invoke_model_with_response_stream(
                        modelId=model_id, 
                        body=json.dumps(payload)
                    )
                    
                    full_response = ""
                    tokens_used = 0
                    async for event in response.get("body"):
                        chunk = json.loads(event["chunk"]["bytes"].decode())
                        
                        if chunk.get("type") == "content_block_delta":
                            delta = chunk.get("delta", {})
                            if delta.get("type") == "text_delta":
                                text_chunk = delta.get("text", "")
                                if text_chunk:
                                    full_response += text_chunk
                        elif chunk.get("type") == "message_delta":
                            usage = chunk.get("usage", {})
                            if usage:
                                tokens_used = usage.get("output_tokens", 0)
                        elif "content" in chunk:
                            for content_block in chunk["content"]:
                                if content_block["type"] == "text":
                                    text_chunk = content_block["text"]
                                    full_response += text_chunk
                    # Parse JSON
                    summary_json = self._parse_summary_json(full_response)
                    return summary_json, tokens_used
                else:
                    # For non-Claude models, use regular invoke
                    response = await bedrock_runtime.invoke_model(
                        modelId=model_id,
                        body=json.dumps(payload)
                    )
                    
                    response_body = await response["body"].read()
                    response_body = json.loads(response_body.decode("utf-8"))
                    text_response = self._extract_ai_response(response_body, model_id)
                    # Get token usage from response headers (same as chat.py)
                    input_tokens = int(response["ResponseMetadata"]["HTTPHeaders"].get("x-amzn-bedrock-input-token-count", 0))
                    output_tokens = int(response["ResponseMetadata"]["HTTPHeaders"].get("x-amzn-bedrock-output-token-count", 0))
                    tokens_used = input_tokens + output_tokens
                    summary_json = self._parse_summary_json(text_response)
                    return summary_json, tokens_used
                    
        except Exception as e:
            logger.error(f"Error generating AI summary: {e}")
            # Fallback to basic summary if AI fails
            fallback = self._generate_fallback_summary(conversation_context)
            return {"executive_summary": fallback}, 0

    def _create_summary_prompt(self, conversation_context: str) -> str:
        """
        Create a comprehensive prompt for AI summary generation that preserves detailed requirements and returns strict JSON with six sections
        """
        return f"""You are an expert AI analyst tasked with creating a comprehensive, systematic summary of a lab session conversation.

CONVERSATION CONTEXT:
{conversation_context}

SUMMARY REQUIREMENTS:

1. EXECUTIVE SUMMARY (2-3 sentences):
   - Provide a high-level overview of what this session was about
   - Mention the main participants and their roles

2. KEY TOPICS DISCUSSED:
   - List and briefly describe the main topics or themes
   - Identify any technical concepts, problems, or solutions mentioned

3. PARTICIPANT ENGAGEMENT:
   - Analyze how different participants contributed
   - Note any questions, answers, or collaborative problem-solving

4. TECHNICAL DETAILS (if applicable):
   - Extract any code snippets, technical specifications, or methodologies
   - Identify tools, technologies, or frameworks mentioned

5. DECISIONS & OUTCOMES:
   - Summarize any decisions made during the session
   - Note any conclusions, next steps, or action items

6. SESSION METRICS:
   - Brief mention of session length and message count
   - Any notable patterns in the conversation flow

INSTRUCTIONS:
- Be objective and factual in your analysis
- Use clear, professional language
- Focus on extracting actionable insights and key information
- If the conversation is technical, maintain technical accuracy
- Keep the summary comprehensive but concise (aim for 300-500 words)

OUTPUT FORMAT (STRICT):
- Return ONLY a valid JSON object (no prose before or after) with EXACTLY these six keys:
  - executive_summary
  - key_topics_discussed
  - participant_engagement
  - technical_details
  - decisions_and_outcomes
  - session_metrics
- Each value must be a bullet-point list, where each bullet is 1–2 sentences.
- Do not include any additional keys or fields. If a section is not applicable, return an empty string for that key.
"""


    def _parse_summary_json(self, text: str) -> Dict[str, Any]:
        try:
            # Extract JSON between first '{' and last '}' if extra text present
            start = text.find('{')
            end = text.rfind('}')
            if start != -1 and end != -1 and end > start:
                candidate = text[start:end+1]
            else:
                candidate = text
            parsed = json.loads(candidate)
            # Ensure only expected keys exist; coerce to strings
            expected_keys = [
                "executive_summary",
                "key_topics_discussed",
                "participant_engagement",
                "technical_details",
                "decisions_and_outcomes",
                "session_metrics",
            ]
            sanitized: Dict[str, Any] = {}
            for key in expected_keys:
                value = parsed.get(key, "")
                if isinstance(value, (list, dict)):
                    value = json.dumps(value)
                elif not isinstance(value, str):
                    value = str(value)
                sanitized[key] = value
            return sanitized
        except Exception:
            # Fallback minimal JSON
            return {
                "executive_summary": text.strip()[:2000],
                "key_topics_discussed": "",
                "participant_engagement": "",
                "technical_details": "",
                "decisions_and_outcomes": "",
                "session_metrics": "",
            }

    def _generate_fallback_summary(self, conversation_context: str) -> str:
        """
        Generate a basic fallback summary if AI generation fails
        """
        lines = conversation_context.split('\n')
        message_count = len([line for line in lines if line.startswith('[Message')])
        
        summary = f"Session Summary (AI generation unavailable)\n\n"
        summary += f"Total Messages: {message_count}\n"
        summary += f"Conversation Length: {len(conversation_context)} characters\n\n"
        summary += "This session contains a conversation between lab members. "
        summary += "The AI summary feature is temporarily unavailable. "
        summary += "Please review the conversation manually for detailed insights."
        
        return summary

    def _build_payload_streaming(self, prompt: str, model_id: str, history: List[dict]) -> Dict[str, Any]:
        """
        Build payload for streaming requests - same logic as chat.py
        """
        # Convert history into formatted text for models that don't support chat natively
        formatted_history = "\n".join([f"{msg['role']}: {msg['content']}" for msg in history[-30:]])

        if model_id.startswith("anthropic.claude-3"):  # Anthropic Claude 3 (supports multi-turn chat natively)
            messages = history[-100:]
            if messages and messages[-1]["role"].lower() == "user":
                messages = messages[:-1]
            messages = messages + [{"role": "user", "content": prompt}]
            return {
                "anthropic_version": "bedrock-2023-05-31",
                "messages": messages,
                "max_tokens": 2000,
                "temperature": 0.7,
                "top_p": 0.9
            }

        elif model_id == "openai.gpt-oss-120b-1:0":
            # OpenAI GPT-OSS-120B style (assume OpenAI chat format)
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            for msg in history[-30:]:
                messages.append({"role": msg["role"].lower(), "content": msg["content"]})
            messages.append({"role": "user", "content": prompt})
            return {
                "messages": messages,
                "max_tokens": 2000,
                "temperature": 0.7,
                "top_p": 0.9
            }
        
        elif "titan" in model_id:  # Amazon Titan (add chat history manually)
            return {
                "inputText": f"{formatted_history}\nUser: {prompt}\nAssistant:",
                "textGenerationConfig": {
                    "maxTokenCount": 2000,
                    "temperature": 0.7,
                    "topP": 0.9
                }
            }

        elif "j2" in model_id:  # AI21 Jurassic-2 (manually add chat history)
            return {
                "prompt": f"{formatted_history}\nUser: {prompt}\nAssistant:",
                "maxTokens": 2000,
                "temperature": 0.7,
                "topP": 0.9
            }

        elif "cohere" in model_id:  # Cohere Command R
            # Cohere expects specific role values: "CHATBOT" and "USER"
            chat_history = []
            for msg in history[-30:]:
                if msg["role"].lower() == "assistant":
                    role = "CHATBOT"
                else:
                    role = "USER"
                chat_history.append({
                    "role": role,
                    "message": msg["content"]
                })
            
            return {
                "message": prompt,
                "chat_history": chat_history,
                "max_tokens": 2000,
                "temperature": 0.7,
                "p": 0.9
            }
        
        elif model_id.startswith("meta.llama"):
            formatted_prompt = ""
            for msg in history[-30:]:
                formatted_prompt += f"<|start_header_id|>{msg['role']}<|end_header_id|>\n{msg['content']}<|eot_id|>\n"

            formatted_prompt += "<|start_header_id|>user<|end_header_id|>\n" + prompt + "<|eot_id|>\n<|start_header_id|>assistant<|end_header_id|>"

            return {
                "prompt": f"<|begin_of_text|>\n{formatted_prompt}",
                "max_gen_len": 512,
                "temperature": 0.1,
                "top_p": 0.95
            }
        
        elif "deepseek" in model_id.lower():  # DeepSeek models
            return {
                "messages": history[-30:] + [{"role": "user", "content": prompt}],
                "temperature": 0.7,
                "max_tokens": 2000,
                "top_p": 0.9,
                "stream": False
            }
        
        elif "jamba" in model_id.lower():  # AI21 Jamba
            return {
                "messages": history[-30:] + [{"role": "user", "content": prompt}],
                "temperature": 0.7,
                "top_p": 0.9,
                "max_tokens": 2000
            }

        else:
            raise ValueError(f"Unsupported model: {model_id}")

    def _extract_ai_response(self, response_body: dict, model_id: str) -> str:
        """Extracts the AI response based on the Bedrock model used - same logic as chat.py"""
        try:
            if "claude" in model_id:  # Anthropic Claude 3
                return " ".join([item["text"] for item in response_body.get("content", []) if item["type"] == "text"]) or "No response generated."
            elif "titan" in model_id:  # Amazon Titan
                return response_body.get("results", [{}])[0].get("outputText", "No response generated.")
            elif "j2" in model_id:  # AI21 Jurassic-2
                return response_body.get("completions", [{}])[0].get("data", {}).get("text", "No response generated.")
            elif "cohere" in model_id:  # Cohere Command R
                # Cohere response format is different
                return response_body.get("text", "No response generated.")
            elif "llama" in model_id:
                response = response_body.get("generation", "")
                return response
            elif "deepseek" in model_id.lower():  # DeepSeek models
                return response_body.get("choices", [{}])[0].get("message", {}).get("content", "No response generated.")
            elif "jamba" in model_id.lower():  # AI21 Jamba
                return response_body.get("choices", [{}])[0].get("message", {}).get("content", "No response generated.")
            elif model_id == "openai.gpt-oss-120b-1:0":
                # OpenAI GPT-OSS-120B chat format
                # Try to extract from 'choices' -> 'message' -> 'content', fallback to 'content' or 'text'
                choices = response_body.get("choices", [])
                if choices and "message" in choices[0] and "content" in choices[0]["message"]:
                    content = choices[0]["message"]["content"]
                elif "content" in response_body:
                    content = response_body["content"]
                elif "text" in response_body:
                    content = response_body["text"]
                else:
                    content = "No response generated."
                # Remove <reasoning>...</reasoning> blocks if present
                content = re.sub(r'<reasoning>.*?</reasoning>', '', content, flags=re.DOTALL).lstrip('\n')
                return content.strip()
            else:
                return "Model not supported."
        except Exception as e:
            logger.error(f"Error extracting response content from {model_id}: {e}", exc_info=True)
            return "Error extracting AI response."
