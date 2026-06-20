
from typing import Type, TypeVar, List, Dict, Optional, Any
from pydantic import BaseModel

from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage
from langchain_core.output_parsers import PydanticOutputParser

from app.domain.interfaces.i_llm_service import ILLMService
from app.domain.exceptions import LLMConnectionError, LLMOutputError, LLMRateLimitError
from app.infrastructure.config import get_logger, settings

logger = get_logger(__name__)

T = TypeVar('T', bound=BaseModel)

class GroqLLMService(ILLMService):
    
    def __init__(
        self,
        api_key: str,
        model: str = "llama-3.1-8b-instant",
        temperature: float = 0.1,
        max_retries: int = 2,
        timeout: int = 20
    ):
        self.model = model
        self.temperature = temperature
        
        try:
            self.client = ChatGroq(
                groq_api_key=api_key,
                model_name=model,
                temperature=temperature,
                max_retries=max_retries,
                timeout=timeout
            )
            logger.info(
                "Groq service initialized",
                model=model,
                temperature=temperature
            )
        except Exception as e:
            logger.error(
                "Failed to initialize Groq service",
                error=str(e),
                model=model
            )
            raise LLMConnectionError(
                "Failed to initialize Groq service",
                provider="Groq",
                model=model
            ) from e
    
    def generate(self, prompt: str, system_message: str = None, temperature: float = 0.1, max_tokens: int = None, stop_sequences: list = None) -> str:
        try:
            logger.debug(
                "Generating text with Groq",
                model=self.model,
                prompt_length=len(prompt)
            )
            
            from langchain_core.messages import SystemMessage
            messages = []
            if system_message:
                messages.append(SystemMessage(content=system_message))
            messages.append(HumanMessage(content=prompt))
            
            response = self.client.invoke(messages)
            
            result = response.content.strip()
            
            if not result:
                raise LLMOutputError(
                    "Groq returned empty response",
                    output=result,
                    expected_format="non-empty text"
                )
            
            logger.debug(
                "Groq generation successful",
                output_length=len(result)
            )
            
            return result
            
        except LLMOutputError:
            raise
            
        except Exception as e:
            error_msg = str(e).lower()
            
            if "rate limit" in error_msg or "429" in error_msg:
                logger.warning(
                    "Groq rate limit exceeded",
                    error=str(e),
                    model=self.model
                )
                raise LLMRateLimitError(
                    "Groq rate limit exceeded",
                    provider="Groq",
                    retry_after=60
                ) from e
            
            logger.error(
                "Groq API call failed",
                error=str(e),
                error_type=type(e).__name__,
                prompt=prompt[:100]
            )
            raise LLMConnectionError(
                f"Groq API call failed: {str(e)}",
                provider="Groq",
                model=self.model
            ) from e

    def generate_text(self, prompt: str, system_message: str = None, **kwargs) -> str:
        return self.generate(prompt, system_message=system_message)

    def generate_structured(self, prompt: str, schema: Type[T]) -> T:
        try:
            logger.debug(
                "Generating structured output with Groq",
                model=self.model,
                schema=schema.__name__,
                prompt_length=len(prompt)
            )
            
            parser = PydanticOutputParser(pydantic_object=schema)
            
            format_instructions = parser.get_format_instructions()
            enhanced_prompt = f"{prompt}\n\n{format_instructions}"
            
            message = HumanMessage(content=enhanced_prompt)
            
            response = self.client.invoke([message])
            
            try:
                result = parser.parse(response.content)
            except Exception as parse_error:
                logger.error(
                    "Failed to parse Groq output",
                    error=str(parse_error),
                    output=response.content[:200],
                    schema=schema.__name__
                )
                raise LLMOutputError(
                    f"Failed to parse Groq output: {str(parse_error)}",
                    output=response.content,
                    expected_format=schema.__name__
                ) from parse_error
            
            logger.debug(
                "Groq structured generation successful",
                schema=schema.__name__,
                result=str(result)[:100]
            )
            
            return result
            
        except (LLMOutputError, LLMRateLimitError):
            raise
            
        except Exception as e:
            error_msg = str(e).lower()
            
            if "rate limit" in error_msg or "429" in error_msg:
                raise LLMRateLimitError(
                    "Groq rate limit exceeded",
                    provider="Groq",
                    retry_after=60
                ) from e
            
            logger.error(
                "Groq structured generation failed",
                error=str(e),
                error_type=type(e).__name__,
                schema=schema.__name__,
                prompt=prompt[:100]
            )
            raise LLMOutputError(
                f"Failed to generate structured output: {str(e)}",
                output=None,
                expected_format=schema.__name__
            ) from e

    def generate_with_tools(self, prompt: str, tools: List[Dict[str, Any]], system_message: Optional[str] = None, temperature: float = 0.1) -> Dict[str, Any]:
        raise NotImplementedError("generate_with_tools is not implemented yet.")

    def generate_streaming(self, prompt: str, system_message: Optional[str] = None, temperature: float = 0.1):
        raise NotImplementedError("generate_streaming is not implemented yet.")

    def count_tokens(self, text: str) -> int:
        return len(text.split())

    def get_model_info(self) -> Dict[str, Any]:
        return {
            "model": self.model,
            "provider": "Groq",
            "temperature": self.temperature,
            "context_window": 4096
        }

    def validate_api_key(self) -> bool:
        try:
            self.client.invoke([HumanMessage(content="ping")])
            return True
        except Exception as e:
            logger.error("API key validation failed", error=str(e))
            return False

    @classmethod
    def from_settings(cls) -> "GroqLLMService":
        return cls(
            api_key=settings.GROQ_API_KEY,
            model=settings.FAST_LLM_MODEL,
            temperature=settings.DEFAULT_TEMPERATURE
        )
