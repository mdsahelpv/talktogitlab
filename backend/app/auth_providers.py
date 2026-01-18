from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, Tuple
try:
    import ldap
    HAS_LDAP = True
except ImportError:
    HAS_LDAP = False
    ldap = None

try:
    from onelogin.saml2.auth import OneLogin_Saml2_Auth
    from onelogin.saml2.utils import OneLogin_Saml2_Utils
    HAS_SAML = True
except ImportError:
    HAS_SAML = False

from fastapi import Request, HTTPException
import jwt
import time
from datetime import datetime, timedelta

from .config import settings


class AuthProvider(ABC):
    """Abstract base class for authentication providers."""

    @abstractmethod
    async def authenticate(self, credentials: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Authenticate user and return user info."""
        pass

    @abstractmethod
    def get_provider_type(self) -> str:
        """Return provider type identifier."""
        pass

if HAS_LDAP:
    class LDAPProvider(AuthProvider):
        """LDAP authentication provider."""

        def __init__(self):
            self.server_uri = settings.ldap_server_uri
            self.base_dn = settings.ldap_base_dn
            self.bind_user = settings.ldap_bind_user
            self.bind_password = settings.ldap_bind_password
            self.user_search_filter = settings.ldap_user_search_filter or "(sAMAccountName={username})"
            self.attributes = ["cn", "mail", "memberOf", "sAMAccountName"]

        def get_provider_type(self) -> str:
            return "ldap"

        async def authenticate(self, credentials: Dict[str, Any]) -> Optional[Dict[str, Any]]:
            """Authenticate user against LDAP server."""
            username = credentials.get("username")
            password = credentials.get("password")

            if not username or not password:
                return None

            try:
                # Initialize LDAP connection
                ldap_client = ldap.initialize(self.server_uri)
                ldap_client.set_option(ldap.OPT_REFERRALS, 0)

                # Bind with service account first
                if self.bind_user and self.bind_password:
                    ldap_client.simple_bind_s(self.bind_user, self.bind_password)

                # Search for user DN
                search_filter = self.user_search_filter.format(username=username)
                search_result = ldap_client.search_s(
                    self.base_dn,
                    ldap.SCOPE_SUBTREE,
                    search_filter,
                    self.attributes
                )

                if not search_result:
                    return None

                user_dn, user_attrs = search_result[0]

                # Try to bind with user credentials
                user_ldap = ldap.initialize(self.server_uri)
                user_ldap.set_option(ldap.OPT_REFERRALS, 0)
                user_ldap.simple_bind_s(user_dn, password)

                # Extract user information
                user_info = {
                    "username": username,
                    "name": user_attrs.get("cn", [b""])[0].decode('utf-8'),
                    "email": user_attrs.get("mail", [b""])[0].decode('utf-8') if user_attrs.get("mail") else None,
                    "groups": [
                        group.decode('utf-8') for group in user_attrs.get("memberOf", [])
                    ],
                    "provider": "ldap",
                    "provider_id": username
                }

                user_ldap.unbind()
                ldap_client.unbind()

                return user_info

            except ldap.INVALID_CREDENTIALS:
                return None
            except Exception as e:
                print(f"LDAP authentication error: {e}")
                return None
else:
    class LDAPProvider(AuthProvider):
        """Dummy LDAP provider when ldap module is missing."""
        def get_provider_type(self) -> str: return "ldap"
        async def authenticate(self, credentials): return None

if HAS_SAML:
    class SAMLProvider(AuthProvider):
        """SAML authentication provider."""

        def __init__(self):
            self.saml_settings = {
                "strict": True,
                "debug": settings.debug,
                "sp": {
                    "entityId": settings.saml_sp_entity_id,
                    "assertionConsumerService": {
                        "url": f"{settings.base_url}/auth/saml/acs",
                        "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST"
                    },
                    "singleLogoutService": {
                        "url": f"{settings.base_url}/auth/saml/sls",
                        "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect"
                    },
                    "NameIDFormat": "urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress",
                    "x509cert": settings.saml_sp_cert,
                    "privateKey": settings.saml_sp_key
                },
                "idp": {
                    "entityId": settings.saml_idp_entity_id,
                    "singleSignOnService": {
                        "url": settings.saml_idp_sso_url,
                        "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect"
                    },
                    "singleLogoutService": {
                        "url": settings.saml_idp_slo_url,
                        "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect"
                    },
                    "x509cert": settings.saml_idp_cert
                }
            }

        def get_provider_type(self) -> str:
            return "saml"

        async def authenticate(self, credentials: Dict[str, Any]) -> Optional[Dict[str, Any]]:
            """Initiate SAML authentication (returns auth URL for redirect)."""
            # SAML typically requires browser redirect flow
            # This method initiates the process
            request_data = credentials.get("request")

            if not request_data:
                return None

            try:
                auth = OneLogin_Saml2_Auth(request_data, self.saml_settings)
                login_url = auth.login()

                return {
                    "redirect_url": login_url,
                    "provider": "saml"
                }

            except Exception as e:
                print(f"SAML authentication initiation error: {e}")
                return None

        async def process_saml_response(self, request: Request) -> Optional[Dict[str, Any]]:
            """Process SAML response after user authentication."""
            try:
                auth = OneLogin_Saml2_Auth(request, self.saml_settings)

                auth.process_response()
                errors = auth.get_errors()

                if errors:
                    print(f"SAML processing errors: {errors}")
                    return None

                if not auth.is_authenticated():
                    return None

                # Extract user attributes
                attributes = auth.get_attributes()
                name_id = auth.get_nameid()

                user_info = {
                    "username": name_id,
                    "name": attributes.get("http://schemas.xmlsoap.org/ws/2005/05/identity/claims/name", [name_id])[0],
                    "email": attributes.get("http://schemas.xmlsoap.org/ws/2005/05/identity/claims/emailaddress", [name_id])[0],
                    "groups": attributes.get("http://schemas.microsoft.com/ws/2008/06/identity/claims/groups", []),
                    "provider": "saml",
                    "provider_id": name_id,
                    "attributes": attributes
                }

                return user_info

            except Exception as e:
                print(f"SAML response processing error: {e}")
                return None
else:
    class SAMLProvider(AuthProvider):
        """Dummy SAML provider when onelogin-saml2 is missing."""
        def get_provider_type(self) -> str: return "saml"
        async def authenticate(self, credentials): return None
        async def process_saml_response(self, request): return None


class OAuthProvider(AuthProvider):
    """Enhanced OAuth provider for enterprise use."""

    def __init__(self, provider_type: str):
        self.provider_type = provider_type
        # Reuse existing OAuth logic but add enterprise features

    def get_provider_type(self) -> str:
        return f"oauth_{self.provider_type}"

    async def authenticate(self, credentials: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Enhanced OAuth authentication with enterprise features."""
        # This would extend the existing GitHub/GitLab OAuth
        # with additional enterprise features like organization membership checks
        access_token = credentials.get("access_token")

        if not access_token:
            return None

        try:
            # Use existing OAuth providers but add enterprise validation
            if self.provider_type == "github":
                # Check organization membership, etc.
                pass
            elif self.provider_type == "gitlab":
                # Check group membership, etc.
                pass

            # Return enhanced user info
            return {
                "provider": f"oauth_{self.provider_type}",
                "access_token": access_token,
                # Additional enterprise fields would be populated
            }

        except Exception as e:
            print(f"OAuth authentication error: {e}")
            return None


class AuthManager:
    """Central authentication manager."""

    def __init__(self):
        self.providers = {
            "oauth_github": OAuthProvider("github"),
            "oauth_gitlab": OAuthProvider("gitlab"),
        }
        if HAS_LDAP:
             self.providers["ldap"] = LDAPProvider()
        if HAS_SAML:
             self.providers["saml"] = SAMLProvider()

        self.jwt_secret = settings.jwt_secret
        self.jwt_algorithm = settings.jwt_algorithm or "HS256"
        self.token_expiry_hours = settings.jwt_expiry_hours or 24

    def get_provider(self, provider_type: str) -> Optional[AuthProvider]:
        """Get authentication provider by type."""
        return self.providers.get(provider_type)

    async def authenticate(self, provider_type: str, credentials: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Authenticate user using specified provider."""
        provider = self.get_provider(provider_type)
        if not provider:
            return None

        return await provider.authenticate(credentials)

    def create_token(self, user_info: Dict[str, Any]) -> str:
        """Create JWT token for authenticated user."""
        payload = {
            "sub": user_info.get("username"),
            "name": user_info.get("name"),
            "email": user_info.get("email"),
            "provider": user_info.get("provider"),
            "groups": user_info.get("groups", []),
            "iat": int(time.time()),
            "exp": int((datetime.utcnow() + timedelta(hours=self.token_expiry_hours)).timestamp())
        }

        token = jwt.encode(payload, self.jwt_secret, algorithm=self.jwt_algorithm)
        return token

    def verify_token(self, token: str) -> Optional[Dict[str, Any]]:
        """Verify and decode JWT token."""
        try:
            payload = jwt.decode(token, self.jwt_secret, algorithms=[self.jwt_algorithm])
            return payload
        except jwt.ExpiredSignatureError:
            return None
        except jwt.InvalidTokenError:
            return None

    def get_available_providers(self) -> List[str]:
        """Get list of available authentication providers."""
        return list(self.providers.keys())


# Global auth manager instance
auth_manager = AuthManager()
