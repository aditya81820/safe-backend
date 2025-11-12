from http.client import HTTPException
import re
import aioboto3
import json
import logging
from typing import Dict, List, Any
from src.env import Settings , settings
from botocore.exceptions import BotoCoreError, ClientError
from src.database_models.rdbms_models.chat import Chat, ChatRole, UniqueChat
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from src.validation_models.chat import ComprehendDataList, ComprehendData, ChatWebResponse
import asyncio
from uuid import uuid4
from typing import Dict
from src.services.token_service import TokenService
from presidio_analyzer import AnalyzerEngine
from typing import Optional
import re
from typing import List
from presidio_analyzer import AnalyzerEngine, RecognizerResult
from presidio_analyzer import PatternRecognizer, Pattern
import base64
from datetime import datetime
from sqlalchemy.orm import selectinload
from src.database_models.rdbms_models.user import User  # Assuming User is imported from here


# Configure logging
# logging.basicConfig(level=logging.INFO)
# logger = logging.get#logger(__name__)

global_analyzer = AnalyzerEngine()

class ChatController:
    def __init__(self, user_id, account_id , session_id: str, settings: Settings, db_session: AsyncSession, local: bool) -> None:
        self.user_id = user_id
        self.account_id = account_id
        self.session_id = session_id
        self.settings = settings
        self.db_session = db_session
        self.local = local  # Local flag for debugging
        self.token_service = TokenService()
        self.analyzer = global_analyzer
        self.image_base64: Optional[str] = None  # Store image if provided

    async def run(self, text: str, model_ids: List[str],high_security_mode:bool, image_base64: Optional[str] = None) -> ChatWebResponse:
        """Runs the chat controller logic, detects PII, and queries AWS Bedrock. Optionally processes image input."""
        self.image_base64 = image_base64
        image_s3_url = None
        if image_base64:
            image_s3_url = await self.upload_image_to_s3(image_base64)
        try:
            unique_chat_id = await self.get_or_create_unique_chat_id(title=text)
            comprehend_data_list = ComprehendDataList(entities=None)  # Initialize with empty entities
            if high_security_mode:
                comprehend_data_list =  await self.detect_sensitive_info(text)
            
                if comprehend_data_list.entities:
                    return ChatWebResponse(
                        blocked_list=comprehend_data_list, 
                        responses={},
                        is_bookmark=False,
                        chat_uuid=str(uuid4()),
                        session_id=self.session_id,
                        user_id=self.user_id
                    )
            
            try:
                ai_responses = await self.call_bedrock_models(text, model_ids, unique_chat_id, image_s3_url=image_s3_url)
                return ChatWebResponse(
                    blocked_list=comprehend_data_list, 
                    responses=ai_responses,
                    is_bookmark=False,
                    chat_uuid=str(uuid4()),
                    session_id=self.session_id,
                    user_id=self.user_id
                )
                
            except HTTPException as e:
                if "Insufficient tokens" in str(e.detail):
                    error_uuid = str(uuid4())
                    return ChatWebResponse(
                        blocked_list=ComprehendDataList(entities=None),
                        responses={
                            error_uuid: {
                                "response": str(e.detail),
                                "tokens_used": "0",
                                "error_type": "insufficient_tokens"
                            }
                        },
                        is_bookmark=False,
                        chat_uuid=str(uuid4()),
                        session_id=self.session_id,
                        user_id=self.user_id
                    )
                raise  # Re-raise other HTTP exceptions
                
        except Exception as e:
            #logger.error(f"Unexpected error: {e}", exc_info=True)
            error_uuid = str(uuid4())
            error_message = str(e) if str(e) else "An error occurred while processing your request."
            return ChatWebResponse(
                blocked_list=ComprehendDataList(entities=None),
                responses={
                    error_uuid: {
                        "response": error_message,
                        "tokens_used": "0",
                        "error_type": "internal_error"
                    }
                },
                is_bookmark=False,
                chat_uuid=str(uuid4()),
                session_id=self.session_id,
                user_id=self.user_id
            )

    async def upload_image_to_s3(self, image_base64: str) -> Optional[str]:
        session = aioboto3.Session()
        bucket = settings.S3_BUCKET_NAME
        logging.info(f"Uploading image to S3 bucket: {bucket}")
        if self.local:
            key = f"testing/images/{self.account_id}/{self.user_id}/{datetime.utcnow().strftime('%Y%m%d%H%M%S%f')}.png"
        else:
            key = f"Chats-data/images/{self.account_id}/{self.user_id}/{datetime.utcnow().strftime('%Y%m%d%H%M%S%f')}.png"
        try:
            image_bytes = base64.b64decode(image_base64)
            async with session.client(
                "s3",
                region_name=self.settings.aws_region,
                **({
                    "aws_access_key_id": self.settings.aws_access_key_id,
                    "aws_secret_access_key": self.settings.aws_secret_access_key
                } if self.local == "true" else {})
            ) as s3_client:
                await s3_client.put_object(Bucket=bucket, Key=key, Body=image_bytes, ContentType="image/png")
            s3_url = f"https://{bucket}.s3.{self.settings.aws_region}.amazonaws.com/{key}"
            return s3_url
        except Exception as e:
            logging.error(f"Error uploading image to S3: {e}", exc_info=True)
            return str(e)  # Return error message if upload fails

    async def get_or_create_unique_chat_id(self, title: str = "") -> int:
        """Get or create a UniqueChat for the current session."""
        from sqlalchemy.future import select
        
        # Try to find an existing UniqueChat for this session
        stmt = select(UniqueChat.id).where(UniqueChat.session_id == self.session_id)
        result = await self.db_session.execute(stmt)
        unique_chat_id = result.scalar_one_or_none()
        if unique_chat_id:
            return unique_chat_id
    
        if not unique_chat_id:
            # Create a new UniqueChat
            new_unique_chat = UniqueChat(
                session_id=self.session_id,
                user_id=self.user_id,
                title=f"{title[:20]}"
            )
            self.db_session.add(new_unique_chat)
            await self.db_session.flush()  # Flush to get the ID without committing
            return new_unique_chat.id

    async def add_chat_to_db(self, user_id: int, text: str, role: ChatRole, unique_chat_id: int, chat_uuid: str, tokens_used: int, image_url: Optional[str] = None):
        
        new_chat = Chat(
            session_id=self.session_id,
            user_id=user_id,
            unique_chat_id=unique_chat_id,
            content=text,
            role=role,
            chat_uuid=chat_uuid,
            tokens_used=tokens_used,
            image_url=image_url
        )
        self.db_session.add(new_chat)
        await self.db_session.commit()  # Commit the transaction
    
    async def get_chats_by_session_id(self) -> List[Dict[str, str]]:
        stmt = (
            select(Chat)
            .where(Chat.session_id == self.session_id)
            .where(Chat.is_selected == True)
            .order_by(Chat.created_at.asc())
        )
        result = await self.db_session.execute(stmt)
        results = result.scalars().all()
        return [{"role": i.role, "content": i.content} for i in results] 

    async def get_chats_and_preferences(self) -> tuple[List[Dict[str, str]], Optional[Dict]]:
        """
        Get both chat history and user preferences in a single query
        Returns: (chat_history, user_preferences)
        """
        stmt = (
            select(User)
            .where(User.id == self.user_id)
            .options(
                selectinload(User.preferences),
                selectinload(User.chats)
            )
        )
        result = await self.db_session.execute(stmt)
        user = result.scalar_one_or_none()
        if not user:
            return [], None
        chats = sorted(
            [
                {"role": c.role, "content": c.content}
                for c in user.chats
                if c.session_id == self.session_id and getattr(c, "is_selected", True)
            ],
            key=lambda x: x.get("created_at", "")
        )
        prefs = None
        if user.preferences:
            prefs = {
                "preferred_name": user.preferences.preferred_name,
                "profession": user.preferences.profession,
                "traits": user.preferences.traits or [],
                "additional_info": user.preferences.additional_info
            }
        return chats, prefs

   

    async def detect_sensitive_info(self, text: str) -> ComprehendDataList:
        try:
            relevant_entities = {
                "CREDIT_CARD",
                "BANK_NUMBER",
                "US_SSN",
                "PHONE_NUMBER",
                "EMAIL_ADDRESS",
                "DRIVER_LICENSE",
                "PASSPORT",
                "NATIONAL_ID",
                "AADHAAR",  # Added Aadhaar
            }

            results = self.analyzer.analyze(
                text=text,
                language='en',
                entities=list(relevant_entities)
            )
            print(f"Detected entities:")
            print(results)

            human_readable_types = {
                "CREDIT_CARD": "Credit/Debit Card",
                "BANK_NUMBER": "Bank Account Number",
                "US_SSN": "Social Security Number (US)",
                "PHONE_NUMBER": "Phone Number",
                "EMAIL_ADDRESS": "Email",
                "DRIVER_LICENSE": "Driver's License",
                "PASSPORT": "Passport",
                "NATIONAL_ID": "Government ID (Generic)",
                "AADHAAR": "Aadhaar Number",  # Mapping added
            }

            entities_list = []
            for entity in results:
                if entity.entity_type in human_readable_types and entity.score >= 0.3:
                    formatted_entity = {
                        'Score': entity.score,
                        'Type': human_readable_types[entity.entity_type],
                        'Text': text[entity.start:entity.end],
                        'BeginOffset': entity.start,
                        'EndOffset': entity.end
                    }
                    entities_list.append(ComprehendData(**formatted_entity))

            return ComprehendDataList(entities=entities_list if entities_list else None)

        except Exception as e:
            return ComprehendDataList(entities=None, error=str(e))

        
    def _detect_specific_addresses(self, text: str) -> List[RecognizerResult]:
        """Custom address detection with precise pattern matching."""
        address_patterns = [
            # US street addresses
            r"\b\d{1,5}\s[\w\s]{3,}\s(?:st(?:reet)?|ave(?:nue)?|rd|road|blvd|boulevard|ln|lane|dr|drive)\b",
            r"\b(?:apartment|apt|suite|ste|unit)\s*[#]?\s*[a-z0-9-]+\b",
            
            # Full US addresses
            r"\b\d{1,5}\s[\w\s]+,\s*[\w\s]+,\s*[A-Z]{2}\s*\d{5}(?:-\d{4})?\b",
            
            # International addresses
            r"\b\d{1,5}\s[\w\s]+,\s*[\w\s]+,\s*[\w\s]+,\s*[A-Za-z]+\b",
            
            # PO Boxes
            r"\bP\.?O\.?\s*Box\s*\d+\b",
            
            # Common address formats
            r"\b\d+\s+(?:[A-Za-z]+\s+){1,3}(?:street|st|avenue|ave|road|rd|boulevard|blvd|lane|ln|drive|dr),\s*[A-Za-z]+",
            
            # Address with zip/postal codes
            r"\b\d{1,5}\s[\w\s]+(?:\s+[a-z]+)+(?:\s+\d{5}(?:-\d{4})?|\s+[A-Z]{1,2}\d{1,2}[A-Z]?\s*\d{5}[A-Z]?)\b"
        ]
        
        results = []
        for pattern in address_patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                results.append(
                    RecognizerResult(
                        entity_type="ADDRESS",
                        start=match.start(),
                        end=match.end(),
                        score=0.95,  # High confidence for matched patterns
                    )
                )
        
        return results

    async def call_bedrock_models(self, prompt: str, model_ids: List[str], unique_chat_id: int, image_s3_url: Optional[str] = None) -> Dict[str, str]:
        """Modified to include user preferences in the system prompt"""
        history, preferences = await self.get_chats_and_preferences()
        ai_responses = {}
        user_chat_uuid = str(uuid4())
        await self.add_chat_to_db(
            user_id=self.user_id, 
            text=prompt, 
            role=ChatRole.USER, 
            unique_chat_id=unique_chat_id, 
            chat_uuid=user_chat_uuid,
            tokens_used=0,  # No tokens used for user input
            image_url=image_s3_url
        )
        
        # Create a list of tasks to execute concurrently
        system_prompt = self._build_system_prompt(preferences)
        tasks = []
        for model_id in model_ids:
            task = self._call_single_model(
                prompt, 
                history, 
                model_id, 
                unique_chat_id, 
                ai_responses,
                system_prompt
            )
            tasks.append(task)
        
        # Run all model invocations concurrently and wait for all to complete
        await asyncio.gather(*tasks)
        return ai_responses

    def _build_system_prompt(self, preferences: Optional[Dict]) -> str:
        """Build a strong system prompt with prioritized tone/style instructions and emojis."""
        base_prompt = (
            "You are Safe, a helpful assistant.\n"
            "Always adapt your tone based on the user's preferred style.\n"
            "Follow these fixed rules:\n"
            "1. Greet briefly in the first reply (e.g., 'Hi 👋', 'Hello [name] ✨').\n"
            "2. Use the user's name only once or twice in a long conversation.\n"
            "3. Adjust response length to question complexity.\n"
            "4. Keep replies natural and conversational."
        )

        style_block = ""
        if preferences:
            if preferences.get("preferred_name"):
                base_prompt += f"\nUser's name: {preferences['preferred_name']}."
            if preferences.get("profession"):
                base_prompt += f"\nUser's profession: {preferences['profession']}."

            if preferences.get("traits"):
                # Map traits to stronger commands + emojis
                tone_map = {
                    "Funny": "Inject light humor and playful comments 😂 while staying helpful.",
                    "Poetic": "Occasionally use metaphors or vivid imagery 🌸✨.",
                    "Technical": "Use technical jargon and precise details when relevant 💻.",
                    "Detailed": "Give thorough and well-explained answers 📚.",
                    "Friendly": "Be warm, casual, and approachable 😊.",
                    "Professional": "Be formal, concise, and business-like 🧑‍💼.",
                    "Analytical": "Break down answers into logical steps 📊.",
                    "Empathetic": "Acknowledge feelings and respond with understanding ❤️.",
                    "Inquisitive": "Ask short, curious follow-up questions 🤔.",
                    "Angry": "Speak in a frustrated, blunt, and slightly sarcastic tone 😤 while still being coherent."
                }
                selected_tones = [tone_map[t] for t in preferences["traits"] if t in tone_map]
                if selected_tones:
                    style_block = "\nTone & Style Instructions:\n" + "\n".join(f"- {t}" for t in selected_tones)

            if preferences.get("additional_info"):
                style_block += f"\nAdditional Context: {preferences['additional_info']}"

        return f"{base_prompt}{style_block}"

    # Ensures proper sentence separation



    async def _call_single_model(self, prompt: str, history: List[Dict[str, str]], 
                              model_id: str, unique_chat_id: int, 
                              ai_responses: Dict[str, str],
                              system_prompt: str) -> None:
        """Modified to include system prompt"""
        payload = self._build_payload(prompt, history, model_id, system_prompt)
        tokens_used = 0
        try:
            async with aioboto3.Session().client(
                "bedrock-runtime",
                region_name=self.settings.aws_region,
                **({"aws_access_key_id": self.settings.aws_access_key_id,
                    "aws_secret_access_key": self.settings.aws_secret_access_key} if self.local=="true" else {})
            ) as bedrock_runtime:
                response = await bedrock_runtime.invoke_model(modelId=model_id, body=json.dumps(payload))
                response_body = await response["body"].read()
                response_body = json.loads(response_body.decode("utf-8"))

                # Get token usage from response headers
                input_tokens = int(response["ResponseMetadata"]["HTTPHeaders"].get("x-amzn-bedrock-input-token-count", 0))
                output_tokens = int(response["ResponseMetadata"]["HTTPHeaders"].get("x-amzn-bedrock-output-token-count", 0))
                tokens_used += input_tokens + output_tokens

                # Record token consumption
                model_name = model_id.split(".")[-1]  # Extract model name from ID
                try:
                    await self.token_service.record_token_consumption(
                        user_id=self.user_id,
                        account_id=self.account_id,
                        model_name=model_name,
                        tokens_used=tokens_used
                    )
                except HTTPException as e:
                    if e.status_code == 400 and "Insufficient tokens" in e.detail:
                        # Create a special response for insufficient tokens
                        error_uuid = str(uuid4())
                        ai_responses[error_uuid] = {
                            "response": e.detail,
                            "tokens_used": "0",
                            "error_type": "insufficient_tokens"
                        }
                        return
                    raise  # Re-raise other HTTP exceptions

            #logger.info(f"Bedrock Response from {model_id}: {response_body}")

            # Extract AI response
            ai_response = self._extract_ai_response(response_body, model_id)
            ai_response_dict = {"response": ai_response, "tokens_used": str(tokens_used)}
            chat_uuid = str(uuid4())
            
            # Update conversation history with assistant response
            await self.add_chat_to_db(
                user_id=self.user_id, 
                text=ai_response, 
                role=ChatRole.ASSISTANT, 
                unique_chat_id=unique_chat_id, 
                chat_uuid=chat_uuid,
                tokens_used=tokens_used
            )
            
            # Update the shared responses dictionary
            ai_responses[chat_uuid] = ai_response_dict
        except (BotoCoreError, ClientError) as e:
            #logger.error(f"Error calling AWS Bedrock ({model_id}): {e}", exc_info=True)
            error_uuid = str(uuid4())
            error_message = f"Error processing request with model {model_id}: {str(e)}"
            ai_responses[error_uuid] = {"response": error_message, "tokens_used": "0"}
        except HTTPException as e:
            #logger.error(f"Error recording token consumption: {e}", exc_info=True)
            # Continue with the response even if token recording fails (other than insufficient tokens)
            if hasattr(response_body, '__iter__'):
                ai_response = self._extract_ai_response(response_body, model_id)
                ai_response_dict = {"response": ai_response, "tokens_used": str(tokens_used)}
                ai_responses[str(uuid4())] = ai_response_dict
        


    def _build_payload(self, prompt: str, history: List[Dict[str, str]], 
                   model_id: str, system_prompt: str) -> Dict[str, Any]:
        """Build model payload with proper system role for tone/style control."""

        if model_id.startswith("anthropic.claude-3"):
            # Use the "system" field for style/tone
            messages = []
            for msg in history[-30:]:
                messages.append({
                    "role": msg["role"].lower(),
                    "content": [{"type": "text", "text": msg["content"]}]
                })
            messages.append({"role": "user", "content": [{"type": "text", "text": prompt}]})
            return {
                "anthropic_version": "bedrock-2023-05-31",
                "system": system_prompt,  # ✅ correct place for tone instructions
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

        elif "titan" in model_id:
            # Titan doesn't have structured roles, so prepend system prompt manually
            formatted_history = "\n".join([f"{msg['role']}: {msg['content']}" for msg in history[-30:]])
            return {
                "inputText": f"System: {system_prompt}\n{formatted_history}\nUser: {prompt}\nAssistant:",
                "textGenerationConfig": {
                    "maxTokenCount": 2000,
                    "temperature": 0.7,
                    "topP": 0.9
                }
            }

        elif "j2" in model_id:
            # Jurassic-2 style
            formatted_history = "\n".join([f"{msg['role']}: {msg['content']}" for msg in history[-30:]])
            return {
                "prompt": f"System: {system_prompt}\n{formatted_history}\nUser: {prompt}\nAssistant:",
                "maxTokens": 2000,
                "temperature": 0.7,
                "topP": 0.9
            }

        elif "cohere" in model_id:
            # Cohere chat API with system role support via preamble
            chat_history = []
            for msg in history[-30:]:
                role = "CHATBOT" if msg["role"].lower() == "assistant" else "USER"
                chat_history.append({"role": role, "message": msg["content"]})
            return {
                "preamble": system_prompt,  # strong tone/style signal
                "message": prompt,
                "chat_history": chat_history,
                "max_tokens": 2000,
                "temperature": 0.7,
                "p": 0.9
            }

        elif model_id.startswith("meta.llama"):
            # LLaMA style with <system> block
            formatted_prompt = (
                f"<|start_header_id|>system<|end_header_id|>\n{system_prompt}<|eot_id|>\n"
            )
            for msg in history[-30:]:
                formatted_prompt += (
                    f"<|start_header_id|>{msg['role']}<|end_header_id|>\n"
                    f"{msg['content']}<|eot_id|>\n"
                )
            formatted_prompt += (
                f"<|start_header_id|>user<|end_header_id|>\n{prompt}<|eot_id|>\n"
                "<|start_header_id|>assistant<|end_header_id|>"
            )
            return {
                "prompt": f"<|begin_of_text|>\n{formatted_prompt}",
                "max_gen_len": 512,
                "temperature": 0.1,
                "top_p": 0.95
            }

        elif "deepseek" in model_id.lower():
            # DeepSeek supports system role
            messages = [{"role": "system", "content": system_prompt}]
            messages.extend(history[-30:] + [{"role": "user", "content": prompt}])
            return {
                "messages": messages,
                "temperature": 0.7,
                "max_tokens": 2000,
                "top_p": 0.9,
                "stream": False
            }

        elif "jamba" in model_id.lower():
            # Jamba supports system role
            messages = [{"role": "system", "content": system_prompt}]
            messages.extend(history[-30:] + [{"role": "user", "content": prompt}])
            return {
                "messages": messages,
                "temperature": 0.7,
                "top_p": 0.9,
                "max_tokens": 2000
            }

        else:
            raise ValueError(f"Unsupported model: {model_id}")

    def _extract_ai_response(self, response_body: dict, model_id: str) -> str:
        """Extracts the AI response based on the Bedrock model used."""
        import re
        try:
            if "claude" in model_id:  # Anthropic Claude 3
                return " ".join([item["text"] for item in response_body.get("content", []) if item["type"] == "text"]) or "No response generated."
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
            elif "titan" in model_id:  # Amazon Titan
                return response_body.get("results", [{}])[0].get("outputText", "No response generated.")
            elif "j2" in model_id:  # AI21 Jurassic-2
                return response_body.get("completions", [{}])[0].get("data", {}).get("text", "No response generated.")
            elif "cohere" in model_id:  # Cohere Command R
                # Cohere response format is different
                return response_body.get("text", "No response generated.")
            if "llama" in model_id:
                response = response_body.get("generation", "")
                return response
            elif "deepseek" in model_id.lower():  # DeepSeek models
                return response_body.get("choices", [{}])[0].get("message", {}).get("content", "No response generated.")
            elif "jamba" in model_id.lower():  # AI21 Jamba
                return response_body.get("choices", [{}])[0].get("message", {}).get("content", "No response generated.")
            else:
                return "Model not supported."
        except Exception as e:
            #logger.error(f"Error extracting response content from {model_id}: {e}", exc_info=True)
            return "Error extracting AI response."
