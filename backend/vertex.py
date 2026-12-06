"""Server-side configuration and credentials for regional Vertex AI Live sessions."""

from threading import Lock
import re

import google.auth
from google.auth.transport.requests import Request


class VertexLive:
    def __init__(self, project, location="us-central1"):
        self.project = project
        self.location = location
        self._credentials = None
        self._lock = Lock()

    @property
    def endpoint(self):
        # The region becomes part of the hostname receiving the OAuth token.
        if not re.fullmatch(r"[a-z]+(?:-[a-z]+)+[0-9]+", self.location):
            raise ValueError("Invalid Vertex AI region")
        return (
            f"wss://{self.location}-aiplatform.googleapis.com/ws/"
            "google.cloud.aiplatform.v1.LlmBidiService/BidiGenerateContent"
        )

    @property
    def model(self):
        return (
            f"projects/{self.project}/locations/{self.location}/publishers/google/"
            "models/gemini-live-2.5-flash-native-audio"
        )

    def access_token(self):
        if not self.project:
            raise ValueError("Set GOOGLE_CLOUD_PROJECT to the credited project ID")
        with self._lock:
            if self._credentials is None:
                self._credentials, _ = google.auth.default(
                    scopes=["https://www.googleapis.com/auth/cloud-platform"],
                    quota_project_id=self.project,
                )
            if not self._credentials.valid:
                self._credentials.refresh(Request())
            return self._credentials.token
