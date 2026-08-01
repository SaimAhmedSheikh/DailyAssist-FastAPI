import httpx
from typing import Any, Optional
import firebase_admin
from firebase_admin import credentials, messaging
import os
import json
# Initialize once at app startup
cred = credentials.Certificate("secrets/serviceAccountKey.json")
# cred_json = json.loads(os.getenv("FIREBASE_CREDENTIALS_JSON") or '{}')
# firebase_admin.initialize_app(credentials.Certificate(cred_json))
firebase_admin.initialize_app(cred)


class NotificationService:
    def __init__(self):
        self.client = httpx.AsyncClient()
    
    async def send_notification(
        self,
        token: str,
        title: str,
        body: str,
        data: Optional[dict[str, Any]] = None
    ) -> Any:
        """Send push notification to user"""
        
        return await self._send_fcm(token, title, body, data)
    
    async def _send_fcm(
        self,
        token: str,
        title: str,
        body: str,
        data: Optional[dict[str, Any]] = None,
    ):
        message = messaging.Message(
            notification=messaging.Notification(
                title=title,
                body=body,
            ),
            data=data or {},
            token=token,
        )
        response = messaging.send(message)
        return response
