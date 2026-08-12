import logging
import os
import json
import uuid
from motor.motor_asyncio import AsyncIOMotorClient
from backend.app.config import settings

logger = logging.getLogger("agentflow.db")

class JsonCollection:
    def __init__(self, collection_name, file_path):
        self.collection_name = collection_name
        self.file_path = file_path
        
    def _read(self):
        if not os.path.exists(self.file_path):
            return []
        try:
            with open(self.file_path, "r") as f:
                db_data = json.load(f)
                return db_data.get(self.collection_name, [])
        except Exception:
            return []
            
    def _write(self, data):
        db_data = {}
        if os.path.exists(self.file_path):
            try:
                with open(self.file_path, "r") as f:
                    db_data = json.load(f)
            except Exception:
                db_data = {}
        db_data[self.collection_name] = data
        try:
            with open(self.file_path, "w") as f:
                json.dump(db_data, f, indent=2)
        except Exception:
            pass

    async def insert_one(self, document):
        if "_id" not in document:
            document["_id"] = str(uuid.uuid4())
        data = self._read()
        data.append(document)
        self._write(data)
        return document

    async def find_one(self, query):
        data = self._read()
        for doc in data:
            if self._match(doc, query):
                return doc
        return None

    async def update_one(self, query, update_op):
        data = self._read()
        updated = False
        for doc in data:
            if self._match(doc, query):
                set_data = update_op.get("$set", {})
                for k, v in set_data.items():
                    if "." in k:
                        parts = k.split(".")
                        curr = doc
                        for p in parts[:-1]:
                            if p not in curr:
                                curr[p] = {}
                            curr = curr[p]
                        curr[parts[-1]] = v
                    else:
                        doc[k] = v
                updated = True
                break
        if updated:
            self._write(data)
        return updated

    async def count_documents(self, query):
        data = self._read()
        count = 0
        for doc in data:
            if self._match(doc, query):
                count += 1
        return count

    def find(self, query):
        data = self._read()
        results = [doc for doc in data if self._match(doc, query)]
        return JsonCursor(results)

    async def create_index(self, *args, **kwargs):
        pass

    def _match(self, doc, query):
        for k, v in query.items():
            if k == "event_type" and isinstance(v, dict) and "$in" in v:
                if doc.get(k) not in v["$in"]:
                    return False
            elif isinstance(v, dict):
                # Simple dictionary matches for complex queries if any
                pass
            elif doc.get(k) != v:
                return False
        return True

class JsonCursor:
    def __init__(self, results):
        self.results = results

    def sort(self, field, direction=-1):
        reverse = direction == -1
        try:
            self.results.sort(key=lambda x: x.get(field, ""), reverse=reverse)
        except Exception:
            pass
        return self

    def limit(self, n):
        self.results = self.results[:n]
        return self

    async def to_list(self, length=100):
        return self.results[:length]

class JsonDatabaseWrapper:
    def __init__(self, file_path):
        self.file_path = file_path
        self.workflows = JsonCollection("workflows", file_path)
        self.checkpoints = JsonCollection("checkpoints", file_path)
        self.events = JsonCollection("events", file_path)
        self.approvals = JsonCollection("approvals", file_path)
        self.executions = JsonCollection("executions", file_path)

class Database:
    client = None
    db = None
    fallback = False

    async def connect(self):
        try:
            # Attempt a connection with a very low timeout to fail fast if down
            self.client = AsyncIOMotorClient(settings.MONGODB_URI, serverSelectionTimeoutMS=2000)
            # Trigger server selection to verify connectivity
            await self.client.admin.command('ping')
            
            db_name = settings.MONGODB_URI.split("/")[-1].split("?")[0] or "agentflow"
            self.db = self.client[db_name]
            logger.info(f"Connected to MongoDB: {db_name}")
            await self.create_indexes()
        except Exception as e:
            logger.warning(f"MongoDB connection failed: {e}. Falling back to JSON file-based database.")
            self.fallback = True
            db_file = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "agentflow_db.json")
            self.db = JsonDatabaseWrapper(db_file)

    async def close(self):
        if self.client and not self.fallback:
            self.client.close()
            logger.info("Closed MongoDB connection")

    async def create_indexes(self):
        if self.fallback:
            return
        await self.db.workflows.create_index("workflow_id", unique=True)
        await self.db.checkpoints.create_index([("workflow_id", 1), ("checkpoint_id", 1)], unique=True)
        await self.db.events.create_index("workflow_id")
        await self.db.events.create_index("timestamp")
        await self.db.approvals.create_index("approval_id", unique=True)
        await self.db.approvals.create_index("workflow_id")
        await self.db.executions.create_index("execution_id", unique=True)
        await self.db.executions.create_index("workflow_id")
        logger.info("MongoDB indexes verified/created")

db_client = Database()
