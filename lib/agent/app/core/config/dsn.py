"""
@title DSN helpers
@notice Make one Prisma-style `DATABASE_URL` usable by the raw MySQL drivers.
@dev Prisma accepts `?schema=public`, `?connection_limit=12` and friends; raw
@dev drivers (`aiomysql`, `pymysql`, the checkpointer's parser) either reject
@dev unknown query params or silently ignore them. Strip Prisma-only params
@dev here so one `DATABASE_URL` works everywhere.
@dev `mysql_conn_kwargs` exists because aiomysql/pymysql take keyword
@dev arguments, not a URL: the same `DATABASE_URL` feeds
@dev `aiomysql.create_pool(...)`, a one-shot `pymysql.connect(...)` in tests,
@dev and the checkpointer (which parses a URL).
"""

from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# @notice Query params only Prisma understands.
# @dev `unix_socket` is kept: the MySQL checkpointer reads it out of the query
# @dev string to support socket connections.
_PRISMA_ONLY_PARAMS = frozenset({"schema", "connection_limit", "pool_timeout", "connect_timeout"})


def mysql_dsn(raw: str) -> str:
    """
    @notice Return a MySQL-driver-safe DSN by dropping Prisma-only query params.
    @dev A literal `localhost` host is rewritten to `127.0.0.1` (unless the URL
    @dev asks for a unix socket): pymysql/aiomysql treat "localhost" as "use the
    @dev default socket path", and MariaDB is published on TCP only, so a DSN
    @dev that works for the Node server (mysql2 dials TCP) would fail with
    @dev "Can't connect to MySQL server on 'localhost'" here.
    @dev Caveat: when every query param is Prisma-only and the host is not
    @dev `localhost`, the early return hands back `raw` with those params still
    @dev in it (e.g. `mysql://u:p@db/kosply?schema=public` is unchanged).
    @param raw The `DATABASE_URL`.
    @return The rewritten URL, or `raw` itself (see the caveat).
    """
    parts = urlsplit(raw)
    params = dict(parse_qsl(parts.query)) if parts.query else {}
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query) if k not in _PRISMA_ONLY_PARAMS])
    netloc = parts.netloc
    if parts.hostname == "localhost" and not params.get("unix_socket"):
        userinfo, _, hostport = netloc.rpartition("@")
        netloc = (f"{userinfo}@" if userinfo else "") + hostport.replace("localhost", "127.0.0.1", 1)
    if not query and not params.get("unix_socket") and netloc == parts.netloc:
        return raw
    return urlunsplit((parts.scheme, netloc, parts.path, query, parts.fragment))


def mysql_conn_kwargs(raw: str) -> dict:
    """
    @notice Parse a `mysql://` URL into kwargs for `aiomysql.connect` /
    @notice `pymysql.connect`.
    @dev Same `localhost` rule as `mysql_dsn`: without a `unix_socket` param
    @dev the host becomes `127.0.0.1` so the driver dials TCP instead of a
    @dev socket that does not exist on the host. Every other query param is
    @dev ignored. User and password are taken as written (not percent-decoded).
    @param raw The `DATABASE_URL`.
    @return `host`, `port` (default 3306), `user`, `password`, `db` (None for
      an empty path), plus `unix_socket` when the URL asks for one.
    @throws ValueError On an empty URL, so callers keep their own guard.
    """
    if not raw:
        raise ValueError("empty database URL")
    parts = urlsplit(raw)
    params = dict(parse_qsl(parts.query))
    kwargs = {
        "host": parts.hostname or "localhost",
        "port": parts.port or 3306,
        "user": parts.username or "",
        "password": parts.password or "",
        "db": parts.path.lstrip("/") or None,
    }
    if params.get("unix_socket"):
        kwargs["unix_socket"] = params["unix_socket"]
    elif kwargs["host"] == "localhost":
        kwargs["host"] = "127.0.0.1"
    return kwargs
