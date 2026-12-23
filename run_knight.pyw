import sys


def main():
    if "--listen" in sys.argv[1:]:                            # these two must stay free of Qt
        from knight.listen import listen
        return listen()
    if "--stop-listening" in sys.argv[1:]:
        from knight.listen import stop_listening
        return stop_listening()
    from knight.app import main as knight
    return knight()


if __name__ == "__main__":
    raise SystemExit(main())
