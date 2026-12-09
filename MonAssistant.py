"""Point d'entrée de « Mon Assistant.exe » (version installée).

    Mon Assistant.exe                  -> l'assistant
    Mon Assistant.exe --configurer     -> la configuration (numéro de client, niveau, voix...)
    Mon Assistant.exe --fleche ...     -> la flèche à l'écran (lancée par l'assistant lui-même)
"""
import multiprocessing
import sys


def run():
    args = sys.argv[1:]
    if args[:1] == ["--fleche"]:
        from app import overlay
        overlay.main(args[1:])
    elif args[:1] == ["--configurer"]:
        from app import configurer
        sys.argv = [sys.argv[0]] + args[1:]
        configurer.main()
    else:
        from app.main import main
        main()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    run()
