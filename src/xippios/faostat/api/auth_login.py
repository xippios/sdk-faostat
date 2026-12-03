"""``POST /auth/login``: ``auth_login``, the FAO account's login.

Reference: ``docs/upstream/openapi/faostat_openapi.yaml``, path ``/auth/login``, operation
``auth_login``: "Returns AccessToken, IdToken and RefreshToken from Cognito by providing
username and password", the request body ``application/x-www-form-urlencoded`` with the
required fields ``username`` ("usually an email") and ``password``, the answer the
``Auth`` schema; ``400`` Bad Request and ``401`` Unauthorized are documented without a
body. Recorded (``tests/fixtures/auth_login/``): HTTP 400 with a JSON body whose
``__type`` is ``UserNotFoundException`` for an unknown user and
``NotAuthorizedException`` for a wrong password.

The package's client logs in by itself (``_client.LoginAuth``), on this path with these
fields; this wrapper is the operation as upstream documents it, for a caller that wants
the tokens, and the exchange the fixture recorder records. It sends no bearer
(``auth=None``), through core's ``post_json``, which decodes the JSON answer and never
caches it (a POST). A refusal of the credentials, HTTP 400 with
Cognito's ``UserNotFoundException`` or ``NotAuthorizedException``, is ``AuthError``
(``_client.classify``), naming the status and the ``__type``; HTTP 401 is ``AuthError``
by core's mapping.
"""

from xippios.core import parse

from xippios.faostat._client import LOGIN_PATH, SOURCE, client
from xippios.faostat.models import Auth

__all__ = ["ENDPOINT", "auth_login"]

ENDPOINT = "auth_login"
"""The operation's ``operationId``."""


async def auth_login(username: str, password: str) -> Auth:
    """Call ``auth_login``: log in with an account's user name and password; its tokens.

    Args:
        username: ``username``, the account's user name, its e-mail.
        password: ``password``, the account's password.

    Returns:
        The tokens, each a ``SecretStr``, and ``ExpiresIn``.

    Raises:
        AuthError: The credentials were refused: HTTP 400 with ``UserNotFoundException``
            (an unknown user) or ``NotAuthorizedException`` (a wrong password), or HTTP 401.
        ValidationError: The answer is not the documented ``Auth``.
    """
    payload = await client.post_json(
        LOGIN_PATH, data={"username": username, "password": password}, auth=None
    )
    return parse(Auth, payload, source=SOURCE, endpoint=ENDPOINT)
