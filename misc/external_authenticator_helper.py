"""
External Authentication
 
This module provides functionality for handling external authentication using JWT tokens within a FastAPI application.
It defines custom authentication schemes and utilities to validate and decode JWT tokens to ensure secure access to API endpoints.
"""
 
import time
import logging
from typing import List, Optional
 
import requests
import azure.functions as func
from jose import jwt, JWTError
 
from config.settings import (
    TENANT_ID,
    API_URI,
    APP_ID_ROLES,
    AUTHORITY_URL,
    ISSUER_URL,
    AUTH_BYPASS,
    JWKS_URL,
    ACCESS_ROLE
)

logger = logging.getLogger(__name__)
 
 
class TokenValidationError(Exception):
    """Custom exception for token validation errors."""
    def __init__(self, message: str, status_code: int = 401):
        self.message = message
        self.status_code = status_code
        super().__init__(self.message)
 
 
class TokenPayload:
    """Token payload data class for Azure Functions."""
    def __init__(self, **kwargs):
        self.aud = kwargs.get("aud", "")
        self.exp = kwargs.get("exp")
        self.nbf = kwargs.get("nbf")
        self.iss = kwargs.get("iss", "")
        self.sub = kwargs.get("sub", "")
        self.azp = kwargs.get("azp", "")
        self.roles = kwargs.get("roles", [])
        self.groups = kwargs.get("groups", [])
        self.scp = kwargs.get("scp")
 
 
class ExternalAuthenticator:
    """
    Handles external authentication using JWT tokens for Azure Functions.
 
    Attributes:
        tenant_id (str): Tenant ID for authentication.
        api_audience (str): API audience for token validation.
        app_id_to_retrieve (str): Application ID for retrieving roles.
        authority (str): Authority URL for token validation.
        issuer (str): Issuer URL for token validation.
        jwks_url (str): URL for retrieving public keys.
        cached_keys (dict): Cached public keys for JWT validation.
        last_key_fetch_time (int): Timestamp of the last key fetch.
        key_cache_ttl (int): Time-to-live for cached keys in seconds.
 
    Methods:
        get_public_keys(): Fetches or retrieves cached public keys for JWT validation.
        validate_token(token: str): Validates and decodes a JWT token.
    """
 
    def __init__(self):
        """
        Initializes the ExternalAuthenticator with default values and configurations.
        """
        self.tenant_id = TENANT_ID
        self.api_audience = API_URI.replace("api://", "")
        self.app_id_to_retrieve = APP_ID_ROLES
        self.authority = AUTHORITY_URL
        self.access_role = ACCESS_ROLE
        self.issuer = ISSUER_URL
        self.jwks_url = JWKS_URL
        self.cached_keys = None
        self.last_key_fetch_time = 0
        self.key_cache_ttl = 24 * 60 * 60  # Cache keys for 24 hours
 
    def get_public_keys(self):
        """
        Retrieves public keys from the JWKS URL or returns cached keys if available.
 
        Returns:
            dict: Public keys used for JWT validation.
 
        Raises:
            Exception: If the public keys cannot be fetched.
        """
        current_time = time.time()
        if (
            self.cached_keys
            and (current_time - self.last_key_fetch_time) < self.key_cache_ttl
        ):
            return self.cached_keys
        else:
            response = requests.get(self.jwks_url)
            if response.status_code == 200:
                self.cached_keys = response.json()
                self.last_key_fetch_time = current_time
                return self.cached_keys
            else:
                raise Exception(
                    f"Failed to retrieve public keys. Status code: {response.status_code}"
                )
 
    def validate_token(self, token: str):
        """
        Validates and decodes a JWT token using public keys.
 
        Args:
            token (str): The JWT token to validate.
 
        Returns:
            TokenPayload: Decoded and validated token payload.
 
        Raises:
            TokenValidationError: If the token validation fails.
        """
        logger.info("Validating JWT token for Azure Functions")
        try:
            public_keys = self.get_public_keys()
            unverified_header = jwt.get_unverified_header(token)
            rsa_key = {}
 
            for key in public_keys["keys"]:
                if key["kid"] == unverified_header["kid"]:
                    rsa_key = {
                        "kty": key["kty"],
                        "kid": key["kid"],
                        "use": key["use"],
                        "n": key["n"],
                        "e": key["e"],
                    }
                    break
 
            if not rsa_key:
                logger.error("Token validation failed: No matching public key found")
                raise TokenValidationError(
                    "Token validation failed: No matching public key found",
                    401
                )
 
            payload = jwt.decode(
                token,
                rsa_key,
                algorithms=["RS256"],
                audience=self.api_audience,
                issuer=self.issuer,
            )
 
            current_time = int(time.time())
            if "nbf" in payload and current_time < payload["nbf"]:
                logger.error("Token is not valid yet (Not Before).")
                raise TokenValidationError("Token is not valid yet (Not Before).", 401)
            if "exp" in payload and current_time > payload["exp"]:
                logger.error("Token has expired.")
                raise TokenValidationError("Token has expired.", 401)
            if 'roles' in payload and self.access_role not in payload['roles']:
                logger.error("Token validation failed: Incorrect roles.")
                raise TokenValidationError("Token validation failed: Incorrect roles.", 403)
            return TokenPayload(**payload)
        except JWTError as e:
            logger.error(f"Token validation error: {str(e)}")
            raise TokenValidationError(
                f"Token validation error: {str(e)}",
                401
            )
 
 
def validate_request_token(req: func.HttpRequest, auth: ExternalAuthenticator) -> bool:
    """Validate JWT token from Azure Functions HTTP request."""
    # Skip token validation if AUTH_BYPASS is enabled
    if AUTH_BYPASS:
        logger.info("AUTH_BYPASS is enabled. Skipping token validation.")
        return True
    try:
        auth_header = req.headers.get("Authorization")
        if not auth_header:
            logger.error("Missing Authorization header")
            return False
        if not auth_header.startswith("Bearer "):
            logger.error("Invalid Authorization header format")
            return False
        token = auth_header.replace("Bearer ", "")
        auth.validate_token(token)
        logger.info("Token validation successful")
        return True
    except Exception as e:
        logger.error(f"Token validation failed: {str(e)}")
        return False
 