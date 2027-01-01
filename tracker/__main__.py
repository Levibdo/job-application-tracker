"""Explicit local initialization and serving; never bind externally."""
import argparse
import os
from pathlib import Path
from .db import default_path, initialize
from .calendar import DEFAULT_ZONE

def main():
    parser=argparse.ArgumentParser(description="Local application tracker")
    parser.add_argument("--db",type=Path,default=default_path())
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("init")
    server=sub.add_parser("serve")
    server.add_argument("--port",type=int,default=18010)
    server.add_argument("--timezone",default=DEFAULT_ZONE,help="IANA timezone for follow-up dates")
    args=parser.parse_args()
    os.umask(0o077)
    try:
        if args.command=="init":
            initialize(args.db)
            print("Database initialized (no seed).")
        else:
            import uvicorn
            from .api import create_api
            uvicorn.run(create_api(args.db,port=args.port,timezone=args.timezone),host="127.0.0.1",port=args.port,
                        access_log=False,proxy_headers=False,server_header=False,
                        log_level="warning",limit_concurrency=16,timeout_keep_alive=5)
    except (OSError,ValueError):
        parser.exit(1,"Local configuration or storage error. Check private directory and schema.\n")
if __name__=="__main__": main()
