"""Run the Kazakhstan inflation project from raw inputs to Tableau exports."""

import logging
import sys

from src import config as cfg

log = logging.getLogger(__name__)


def check_manual_files() -> None:
    """List all missing manual inputs before starting any downloads."""
    missing = [path for path in cfg.MANUAL_FILES if not path.is_file()]
    if missing:
        names = "\n".join(
            f"  {path.relative_to(cfg.PROJECT_ROOT).as_posix()}" for path in missing
        )
        raise SystemExit(
            f"Missing manual downloads. Save these files at the exact paths below and rerun.\n{names}\n"
            "See README.md for the Bureau and FRED download steps."
        )


def main() -> None:
    """Stop immediately if a stage fails."""
    check_manual_files()
    from src import analyze, clean, download, export_tableau, model

    log.info("Downloading missing Monday exchange rates")
    failures = download.download_rates()
    if failures:
        raise SystemExit(f"NBK download failed for {failures} dates. Rerun to retry.")
    log.info("Cleaning raw inputs")
    clean.main()
    log.info("Running the six analysis questions")
    analyze.main()
    log.info("Fitting and scoring forecasts")
    forecasts = model.main()
    log.info("Exporting Tableau tables")
    export_tableau.main(forecasts)
    log.info("Pipeline complete")


if __name__ == "__main__":
    # Keep the report's Unicode labels readable in redirected Windows output.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
