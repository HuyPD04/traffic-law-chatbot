
from typing import List, Dict, Any, Optional
from pymongo import MongoClient, errors
from pymongo.collection import Collection

from app.domain.interfaces.i_chat_history import IChatHistory
from app.infrastructure.config import settings
from app.infrastructure.config.logger import get_logger

logger = get_logger(__name__)

class MongoHistory(IChatHistory):

    def __init__(self):
        try:
            self.client = MongoClient(settings.MONGO_URI, serverSelectionTimeoutMS=1500)
            self.db = self.client[settings.MONGO_DB_NAME]
            
            self.history_col: Collection = self.db["conversations"]
            
            self.checkpoint_col: Collection = self.db["checkpoints"]
            
            self.client.admin.command('ping')
            logger.info(f"✅ MongoHistory connected to {settings.MONGO_DB_NAME}")
            
        except errors.ConnectionFailure as e:
            logger.warning(f"MongoDB is unavailable: {str(e)}")
            raise e

    def get_history(self, session_id: str) -> List[Dict[str, Any]]:
        try:
            doc = self.history_col.find_one({"session_id": session_id})
            if doc and "messages" in doc:
                return doc["messages"]
            return []
        except Exception as e:
            logger.error(f"Error retrieving history for {session_id}: {str(e)}")
            return []

    def add_message(self, session_id: str, message: Dict[str, Any]) -> None:
        try:
            self.history_col.update_one(
                {"session_id": session_id},
                {"$push": {"messages": message}},
                upsert=True
            )
        except Exception as e:
            logger.error(f"Error adding message to {session_id}: {str(e)}")

    def clear_history(self, session_id: str) -> None:
        try:
            self.history_col.delete_one({"session_id": session_id})
            logger.info(f"Cleared history for session: {session_id}")
        except Exception as e:
            logger.error(f"Error clearing history for {session_id}: {str(e)}")

    def clear_session(self, session_id: str) -> Dict[str, int]:
        deleted_history = self.history_col.delete_one({"session_id": session_id})
        deleted_checkpoints = self.checkpoint_col.delete_many({"thread_id": session_id})
        logger.info(
            f"Cleared session {session_id}: "
            f"{deleted_history.deleted_count} history doc(s), "
            f"{deleted_checkpoints.deleted_count} checkpoint doc(s)"
        )
        return {
            "history_deleted": deleted_history.deleted_count,
            "checkpoints_deleted": deleted_checkpoints.deleted_count,
        }

    def get_checkpoint(self, thread_id: str) -> Optional[Dict[str, Any]]:
        try:
            
            doc = self.checkpoint_col.find_one(
                {"thread_id": thread_id},
                sort=[("ts", -1)]
            )
            
            if doc:
                return doc.get("checkpoint")
            return None
            
        except Exception as e:
            logger.error(f"Error retrieving checkpoint for {thread_id}: {str(e)}")
            return None
