
from typing import Optional

class TrafficLawAgentError(Exception):
    
    def __init__(self, message: str, details: Optional[dict] = None):
        self.message = message
        self.details = details or {}
        super().__init__(self.message)
    
    def __str__(self) -> str:
        if self.details:
            return f"{self.message} | Details: {self.details}"
        return self.message

class DomainError(TrafficLawAgentError):
    pass

class InvalidStateError(DomainError):
    pass

class EntityValidationError(DomainError):
    pass

class InfrastructureError(TrafficLawAgentError):
    pass

class DatabaseConnectionError(InfrastructureError):
    
    def __init__(
        self,
        message: str,
        database_type: str,
        connection_string: Optional[str] = None,
        **kwargs
    ):
        details = {
            "database_type": database_type,
            "connection_string": self._mask_credentials(connection_string)
        }
        details.update(kwargs)
        super().__init__(message, details)
    
    @staticmethod
    def _mask_credentials(conn_str: Optional[str]) -> Optional[str]:
        if not conn_str:
            return None
        import re
        return re.sub(r'://([^:]+):([^@]+)@', r'://\1:****@', conn_str)

class DatabaseQueryError(InfrastructureError):
    
    def __init__(
        self,
        message: str,
        query: Optional[str] = None,
        database_type: Optional[str] = None,
        **kwargs
    ):
        details = {
            "query": query,
            "database_type": database_type
        }
        details.update(kwargs)
        super().__init__(message, details)

class VectorStoreError(InfrastructureError):
    pass

class GraphStoreError(InfrastructureError):
    pass

class CypherQueryError(GraphStoreError):
    
    def __init__(self, message: str, cypher: Optional[str] = None, **kwargs):
        details = {"cypher": cypher}
        details.update(kwargs)
        super().__init__(message, details)

class ApplicationError(TrafficLawAgentError):
    pass

class NodeExecutionError(ApplicationError):
    
    def __init__(
        self,
        message: str,
        node_name: str,
        state_snapshot: Optional[dict] = None,
        **kwargs
    ):
        details = {
            "node_name": node_name,
            "state_snapshot": state_snapshot
        }
        details.update(kwargs)
        super().__init__(message, details)

class WorkflowError(ApplicationError):
    pass

class LLMError(TrafficLawAgentError):
    pass

class LLMOutputError(LLMError):
    
    def __init__(
        self,
        message: str,
        output: Optional[str] = None,
        expected_format: Optional[str] = None,
        **kwargs
    ):
        details = {
            "output": output[:500] if output else None,
            "expected_format": expected_format
        }
        details.update(kwargs)
        super().__init__(message, details)

class LLMConnectionError(LLMError):
    
    def __init__(
        self,
        message: str,
        provider: str,
        model: Optional[str] = None,
        **kwargs
    ):
        details = {
            "provider": provider,
            "model": model
        }
        details.update(kwargs)
        super().__init__(message, details)

class LLMRateLimitError(LLMError):
    
    def __init__(
        self,
        message: str,
        provider: str,
        retry_after: Optional[int] = None,
        **kwargs
    ):
        details = {
            "provider": provider,
            "retry_after": retry_after
        }
        details.update(kwargs)
        super().__init__(message, details)

class RetrievalError(ApplicationError):
    pass

class NoRelevantDocumentsError(RetrievalError):
    
    def __init__(
        self,
        message: str = "No relevant documents found",
        query: Optional[str] = None,
        **kwargs
    ):
        details = {"query": query}
        details.update(kwargs)
        super().__init__(message, details)

class AmbiguousQueryError(RetrievalError):
    
    def __init__(
        self,
        message: str,
        query: Optional[str] = None,
        ambiguity_reason: Optional[str] = None,
        **kwargs
    ):
        details = {
            "query": query,
            "ambiguity_reason": ambiguity_reason
        }
        details.update(kwargs)
        super().__init__(message, details)

class ExternalServiceError(InfrastructureError):
    pass

class WebSearchError(ExternalServiceError):
    
    def __init__(
        self,
        message: str,
        provider: str = "Tavily",
        query: Optional[str] = None,
        **kwargs
    ):
        details = {
            "provider": provider,
            "query": query
        }
        details.update(kwargs)
        super().__init__(message, details)

class ConfigurationError(TrafficLawAgentError):
    
    def __init__(
        self,
        message: str,
        config_key: Optional[str] = None,
        **kwargs
    ):
        details = {"config_key": config_key}
        details.update(kwargs)
        super().__init__(message, details)

class SafetyError(ApplicationError):
    pass

class UnsafeInputError(SafetyError):
    
    def __init__(
        self,
        message: str = "Input failed safety checks",
        reason: Optional[str] = None,
        **kwargs
    ):
        details = {"reason": reason}
        details.update(kwargs)
        super().__init__(message, details)

def get_error_category(error: Exception) -> str:
    if isinstance(error, InfrastructureError):
        return "infrastructure"
    elif isinstance(error, LLMError):
        return "llm"
    elif isinstance(error, ApplicationError):
        return "application"
    elif isinstance(error, DomainError):
        return "domain"
    elif isinstance(error, ConfigurationError):
        return "configuration"
    else:
        return "unknown"

def should_retry(error: Exception) -> bool:
    retry_types = (
        DatabaseConnectionError,
        LLMConnectionError,
        WebSearchError
    )
    
    no_retry_types = (
        LLMRateLimitError,
        UnsafeInputError,
        EntityValidationError,
        ConfigurationError
    )
    
    if isinstance(error, no_retry_types):
        return False
    
    if isinstance(error, retry_types):
        return True
    
    return False
