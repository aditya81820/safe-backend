from src.env import settings
MODELS = {
    "Claude Sonnet 3": "anthropic.claude-3-sonnet-20240229-v1:0",
    "Titan Text G1 - Express": "amazon.titan-text-express-v1",
    "Claude Sonnet 3.7": "anthropic.claude-3-7-sonnet-20250219-v1:0",
    "Claude 3.5 Sonnet" : "anthropic.claude-3-5-sonnet-20240620-v1:0",
    "Claude 3 Opus": "anthropic.claude-3-opus-20240229-v1:0",
    "Claude 3 Haiku" : "anthropic.claude-3-haiku-20240307-v1:0",
    "Llama 3.1 70B Instruct": "meta.llama3-1-70b-instruct-v1:0",
    "Llama 3 8B Instruct": "meta.llama3-8b-instruct-v1:0",
    "Llama 4 Maverick 17B Instruct" : "meta.llama4-maverick-17b-instruct-v1:0",
    "Llama 3.2 11B Instruct": "meta.llama3-2-11b-instruct-v1:0",
    "Llama 3 70B Instruct":"meta.llama3-70b-instruct-v1:0",
    "Llama 3.1 8B Instruct" :"meta.llama3-1-8b-instruct-v1:0",
    "Command R+" : "cohere.command-r-plus-v1:0",
    "Command R" : "cohere.command-r-v1:0",
    "Claude 3.5 Sonnet v2" : "anthropic.claude-3-5-sonnet-20241022-v2:0",
    "DeepSeek-R1" :"deepseek.r1-v1:0",
    "Jamba 1.5 Mini":"ai21.jamba-1-5-mini-v1:0",
    "Jamba 1.5 Large":"ai21.jamba-1-5-large-v1:0",
    "GPT-OSS 120B": "openai.gpt-oss-120b-1:0"
}

MODEL_TASK_MAPPING = {
    "Chat": {
        "enabled": True,
        "models": {
            "Claude Sonnet 3": {
                "enabled": True
            },
            "Titan Text G1 - Express": {
                "enabled": True
            },
            "Command R+" : {
                "enabled" : True
            },
            "Command R" : {
                "enabled" : True
            },
            "Llama 3 8B Instruct":{
                "enabled" : True
            },
            "Llama 3 70B Instruct"  : {
                "enabled" : True
            },  
            "Jamba 1.5 Mini":{
                "enabled" : True
            },  
            "Jamba 1.5 Large":{
                "enabled" : True
            },
            "GPT-OSS 120B": {
                "enabled": True
            },
            # "Claude 3.5 Sonnet" :{
            #     "enabled": False
            # },
            # "Claude 3.5 Sonnet v2":{
            #     "enabled": False
            # },
            "Claude Sonnet 3.7": {
                "enabled": False   
            },
            "Claude 3 Opus" : {
                "enabled": False
            },
            "Claude 3 Haiku":{
                "enabled" : False
            },
            "Llama 3.1 70B Instruct":{
                "enabled" : False
            },
            "Llama 4 Maverick 17B Instruct":{
                "enabled" : False
            },
            # "Llama 3.2 11B Instruct": {
            #     "enabled" : False
            # },
            # "Llama 3.1 8B Instruct": {
            #     "enabled" : False
            # },  
            "DeepSeek-R1" : {
                "enabled" : False
            },  
            
        }
    },
    "Image": {
        "enabled": False,
        "models": {}
    },
    "Math": {
        "enabled": False,
        "models": {}
    }
    # Add more tasks as needed
}

# Token Service Configuration
MONITOR_BACKEND_URL = settings.MONITOR_BACKEND_URL
TOKEN_SERVICE_TIMEOUT = 30  # seconds