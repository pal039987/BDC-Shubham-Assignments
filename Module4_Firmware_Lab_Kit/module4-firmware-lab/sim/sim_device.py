"""Simulated TMPX-1 sensor board, so the labs need no hardware.

The real board answers simple text commands over a serial port. This script
answers the same commands over a local network port, which pyserial can open
like a serial port with the address socket://localhost:5555.

Commands (each ends with a newline):
    READ          ->  T,<hundredths of a degree C>*<checksum>
                      example: T,2350*7C   means 23.50 degrees C
    MODE <name>   ->  OK            (changes how the next READs behave)

Modes, for testing error handling:
    normal   reply with 23.50 degrees C
    hot      reply with 150.00 degrees C (outside the sensor's range)
    silent   do not reply at all (the host must time out)
    corrupt  reply with a wrong checksum

The checksum is the XOR of every character before the '*', as two hex digits.

Run it on its own:      python sim/sim_device.py --port 5555
Stop it:                Ctrl+C
"""
import argparse
import socketserver
import threading

NORMAL_CENTI = 2350
HOT_CENTI = 15000
MODES = ("normal", "hot", "silent", "corrupt")


def checksum(payload: str) -> str:
    """XOR of all characters in payload, as two upper-case hex digits."""
    value = 0
    for ch in payload:
        value ^= ord(ch)
    return f"{value:02X}"


def frame(centi: int) -> str:
    payload = f"T,{centi}"
    return f"{payload}*{checksum(payload)}"


class _Handler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        mode = "normal"
        for raw in self.rfile:
            command = raw.decode("ascii", errors="replace").strip()
            if not command:
                continue
            if command == "READ":
                if mode == "silent":
                    continue
                if mode == "corrupt":
                    good = frame(NORMAL_CENTI)
                    bad_cs = f"{int(good[-2:], 16) ^ 0xFF:02X}"
                    reply = good[:-2] + bad_cs
                else:
                    reply = frame(HOT_CENTI if mode == "hot" else NORMAL_CENTI)
            elif command.startswith("MODE "):
                wanted = command[5:].strip()
                if wanted in MODES:
                    mode = wanted
                    reply = "OK"
                else:
                    reply = "ERR unknown mode"
            else:
                reply = "ERR unknown command"
            self.wfile.write((reply + "\n").encode("ascii"))
            self.wfile.flush()


class SimServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_server(port: int = 0) -> SimServer:
    """Start the simulated device in a background thread and return it.

    port=0 picks a free port; read it from server.server_address[1].
    Call server.shutdown() and server.server_close() to stop it.
    """
    server = SimServer(("127.0.0.1", port), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulated TMPX-1 sensor board")
    parser.add_argument("--port", type=int, default=5555)
    args = parser.parse_args()
    server = SimServer(("127.0.0.1", args.port), _Handler)
    print(f"Simulated TMPX-1 listening on socket://localhost:{args.port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
