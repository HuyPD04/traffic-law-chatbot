
from typing import List, Optional
import os

from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_core.documents import Document

from app.domain.interfaces import IVectorStore
from app.domain.entities import LegalDocument, DocumentSource
from app.domain.exceptions import VectorStoreError, DatabaseConnectionError
from app.infrastructure.config import get_logger, settings

logger = get_logger(__name__)

class ChromaRepo(IVectorStore):
    
    def __init__(
        self,
        persist_directory: str = "./data/chroma_db",
        collection_name: str = "legal_documents",
        embedding_model: str = "intfloat/multilingual-e5-small"
    ):
        self.persist_directory = persist_directory
        self.collection_name = collection_name
        
        try:
            os.makedirs(persist_directory, exist_ok=True)
            
            logger.info(f"Initializing HuggingFace embeddings: {embedding_model}")
            self.embeddings = HuggingFaceEmbeddings(model_name=embedding_model)
            
            logger.info(
                "Initializing ChromaDB client",
                persist_directory=persist_directory,
                collection=collection_name
            )
            self.client = Chroma(
                collection_name=collection_name,
                embedding_function=self.embeddings,
                persist_directory=persist_directory
            )
            
            logger.info("ChromaDB repository initialized successfully", collection=collection_name)
            
        except Exception as e:
            logger.error("Failed to initialize ChromaDB repository", error=str(e), persist_directory=persist_directory)
            raise DatabaseConnectionError(
                "Failed to initialize ChromaDB",
                database_type="ChromaDB",
                connection_string=persist_directory
            ) from e
    
    def search(
        self,
        query: str,
        k: int = 5,
        filter_metadata: Optional[dict] = None
    ) -> List[LegalDocument]:
        try:
            logger.debug(
                "Performing vector similarity search",
                query=query[:100],
                k=k
            )
            
            results = self.client.similarity_search_with_score(
                query=query,
                k=k,
                filter=filter_metadata
            )
            
            legal_docs = []
            for doc, score in results:
                similarity = 1.0 / (1.0 + max(float(score), 0.0))
                legal_doc = self._langchain_doc_to_legal_document(
                    doc,
                    score=similarity
                )
                legal_docs.append(legal_doc)
            
            logger.debug(
                "Vector search completed",
                results_found=len(legal_docs),
                top_score=legal_docs[0].score if legal_docs else None
            )
            
            return legal_docs
            
        except Exception as e:
            logger.error("Vector search failed", error=str(e), query=query[:100], k=k)
            raise VectorStoreError(f"Vector search failed: {str(e)}") from e

    def search_similarity(self, query: str, k: int = 5) -> List[LegalDocument]:
        return self.search(query, k=k)

    def similarity_search_with_score(self, query: str, k: int = 5) -> List:
        try:
            return self.client.similarity_search_with_score(query=query, k=k)
        except Exception as e:
            logger.error("similarity_search_with_score failed", error=str(e))
            return []

    def max_marginal_relevance_search(self, query: str, k: int = 5, fetch_k: int = 20) -> List[LegalDocument]:
        return self.search(query, k=k)

    def health_check(self) -> bool:
        try:
            self.client._collection.count()
            return True
        except Exception:
            return False
    
    def add_documents(
        self,
        documents: List[LegalDocument],
        ids: Optional[List[str]] = None
    ) -> None:
        try:
            logger.info(
                "Adding documents to vector store",
                count=len(documents)
            )
            
            langchain_docs = [
                self._legal_document_to_langchain_doc(doc)
                for doc in documents
            ]
            
            if ids is None:
                ids = [f"doc_{i}" for i in range(len(documents))]
            
            self.client.add_documents(
                documents=langchain_docs,
                ids=ids
            )
            
            logger.info(
                "Documents added successfully",
                count=len(documents)
            )
            
        except Exception as e:
            logger.error(
                "Failed to add documents",
                error=str(e),
                count=len(documents)
            )
            raise VectorStoreError(
                f"Failed to add documents: {str(e)}"
            ) from e
    
    def delete_documents(self, ids: List[str]) -> None:
        try:
            logger.info("Deleting documents", count=len(ids))
            
            self.client.delete(ids=ids)
            
            logger.info("Documents deleted successfully", count=len(ids))
            
        except Exception as e:
            logger.error("Failed to delete documents", error=str(e))
            raise VectorStoreError(
                f"Failed to delete documents: {str(e)}"
            ) from e
    
    def get_collection_stats(self) -> dict:
        try:
            count = self.client._collection.count()
            
            return {
                "collection_name": self.collection_name,
                "document_count": count,
                "persist_directory": self.persist_directory
            }
        except Exception as e:
            logger.error("Failed to get collection stats", error=str(e))
            return {
                "collection_name": self.collection_name,
                "error": str(e)
            }
    
    def _langchain_doc_to_legal_document(
        self,
        doc: Document,
        score: float
    ) -> LegalDocument:
        return LegalDocument(
            content=doc.page_content,
            source=DocumentSource.VECTOR_STORE,
            metadata=doc.metadata,
            score=score,
            article_id=doc.metadata.get("article_id"),
            law_name=doc.metadata.get("law_name")
        )
    
    def _legal_document_to_langchain_doc(
        self,
        legal_doc: LegalDocument
    ) -> Document:
        metadata = legal_doc.metadata.copy()
        
        if legal_doc.article_id:
            metadata["article_id"] = legal_doc.article_id
        if legal_doc.law_name:
            metadata["law_name"] = legal_doc.law_name
        
        return Document(
            page_content=legal_doc.content,
            metadata=metadata
        )
    
    @classmethod
    def from_settings(cls) -> "ChromaRepo":
        return cls(
            persist_directory=settings.CHROMA_PERSIST_DIR,
            collection_name=settings.CHROMA_COLLECTION_NAME,
            embedding_model=settings.EMBEDDING_MODEL
        )
