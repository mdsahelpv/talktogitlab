from authlib.integrations.httpx_client import AsyncOAuth2Client
from .config import settings

class GitHubOAuth:
    def __init__(self):
        self.client_id = settings.github_client_id
        self.client_secret = settings.github_client_secret
        self.authorize_url = "https://github.com/login/oauth/authorize"
        self.access_token_url = "https://github.com/login/oauth/access_token"
        self.api_base_url = "https://api.github.com"

    async def get_user_info(self, access_token: str):
        async with AsyncOAuth2Client(
            client_id=self.client_id,
            client_secret=self.client_secret,
            token={"access_token": access_token, "token_type": "Bearer"}
        ) as client:
            resp = await client.get(f"{self.api_base_url}/user")
            return resp.json()

    async def get_user_repos(self, access_token: str):
        async with AsyncOAuth2Client(
            client_id=self.client_id,
            client_secret=self.client_secret,
            token={"access_token": access_token, "token_type": "Bearer"}
        ) as client:
            resp = await client.get(f"{self.api_base_url}/user/repos")
            return resp.json()

class GitLabOAuth:
    def __init__(self):
        self.client_id = settings.gitlab_client_id
        self.client_secret = settings.gitlab_client_secret
        self.authorize_url = "https://gitlab.com/oauth/authorize"
        self.access_token_url = "https://gitlab.com/oauth/token"
        self.api_base_url = "https://gitlab.com/api/v4"

    async def get_user_info(self, access_token: str):
        async with AsyncOAuth2Client(
            client_id=self.client_id,
            client_secret=self.client_secret,
            token={"access_token": access_token, "token_type": "Bearer"}
        ) as client:
            resp = await client.get(f"{self.api_base_url}/user")
            return resp.json()

    async def get_user_repos(self, access_token: str):
        async with AsyncOAuth2Client(
            client_id=self.client_id,
            client_secret=self.client_secret,
            token={"access_token": access_token, "token_type": "Bearer"}
        ) as client:
            resp = await client.get(f"{self.api_base_url}/projects")
            return resp.json()

github_oauth = GitHubOAuth()
gitlab_oauth = GitLabOAuth()
