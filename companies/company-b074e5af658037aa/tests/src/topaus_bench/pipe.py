"""What a language model's process starts as its tool server: a pipe to the harness, and nothing else."""
import socket
import sys
import threading


def main(path: str) -> None:
    """Join standard input and output to the harness's socket."""
    link = socket.socket(socket.AF_UNIX)
    link.connect(path)

    def back() -> None:
        while data := link.recv(1 << 16):
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()

    threading.Thread(target=back, daemon=True).start()
    for line in sys.stdin.buffer:
        link.sendall(line)
    link.shutdown(socket.SHUT_WR)


if __name__ == "__main__":
    main(sys.argv[1])
