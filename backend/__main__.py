import sys
from dataclasses import replace


def main():
    try:
        import uvicorn
        from .app import create_app
        from .config import Config
    except ModuleNotFoundError as error:
        raise SystemExit(
            f"Missing dependency: {error.name}.\nPython interpreter: {sys.executable}\n"
            "Use START_BlackBoxBrain.bat on Windows or sh start.sh on Linux to prepare and launch the app."
        ) from None
    import socket
    # Reserve the listener before opening SQLite, including simultaneous launches.
    with socket.socket() as sock:
        if sys.platform=='win32':
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        else:
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        sock.bind(('127.0.0.1',4176))
        sock.listen(128)
        app=create_app(replace(Config.from_env(),protect_vault=True))
        server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=4176,proxy_headers=False,access_log=False))
        app.state.desktop.stop=lambda:setattr(server,'should_exit',True)
        server.run(sockets=[sock])


if __name__ == "__main__":
    main()
