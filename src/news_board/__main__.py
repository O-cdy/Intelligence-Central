import sys

from .admin import main as admin_main
from .poll import main as poll_main

command = sys.argv[1] if len(sys.argv) > 1 else ""
if command == "admin":
    raise SystemExit(admin_main())
raise SystemExit(poll_main())
