import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="opsdock-test-")
os.environ["OPSDOCK_DATA_DIR"] = _tmp
os.environ["OPSDOCK_SECRET_KEY"] = "test-secret-key-for-pytest-0123456789"
os.environ.pop("DATABASE_URL", None)
os.environ.pop("OPSDOCK_DATABASE_URL", None)
