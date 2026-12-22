import sys

from .admin import main as admin_main
from .poll import main as poll_main
from .serve import main as serve_main

command = sys.argv[1] if len(sys.argv) > 1 else ""
if command == "admin":
    raise SystemExit(admin_main())
if command == "serve":
    raise SystemExit(serve_main())
if command == "render":
    from .render_offline import main as render_main

    raise SystemExit(render_main(sys.argv[2:]))
if command == "push":
    from .push import main as push_main

    raise SystemExit(push_main())
raise SystemExit(poll_main())
