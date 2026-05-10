from __future__ import annotations

import argparse
import json
import ssl
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path


DEFAULT_OUTPUT_DIR = Path("examples") / "public_estimates"


@dataclass(frozen=True, slots=True)
class SampleEstimate:
    slug: str
    provider: str
    title: str
    url: str


SAMPLE_ESTIMATES: tuple[SampleEstimate, ...] = (
    SampleEstimate(
        slug="stroyexpert-domofon",
        provider="stroyexpert",
        title="Смета ФЕР. установка домофона",
        url="https://www.stroyexpert.net/%D1%81%D0%BC%D0%B5%D1%82%D1%8B2/ks2-5.02-01-02-sistema-domofona.xlsx",
    ),
    SampleEstimate(
        slug="stroyexpert-uteplenie-fasada",
        provider="stroyexpert",
        title="Смета ФЕР. утепление фасада",
        url="https://www.stroyexpert.net/uteplenie-fasada-dk-ugore.-rim.-samarskaya-obl.xlsx",
    ),
    SampleEstimate(
        slug="stroyexpert-sport-ploshadki",
        provider="stroyexpert",
        title="Смета ФЕР. устройство спортивных площадок",
        url="https://www.stroyexpert.net/02-01-01-ustrojstvo-sportivnyix-ploshhadok.xlsx",
    ),
    SampleEstimate(
        slug="stroyexpert-stroitelnye-lesa",
        provider="stroyexpert",
        title="Смета ФЕР. установка и разборка строительных лесов",
        url="https://www.stroyexpert.net/%D1%81%D0%BC%D0%B5%D1%82%D1%8B3/ustanovka-i-razborka-stroitelnyix-lesov.xlsx",
    ),
    SampleEstimate(
        slug="smetnoedelo-otdelochnye-raboty",
        provider="smetnoedelo",
        title="Локальная смета. отделочные работы",
        url="https://smetnoedelo.ru/download.php?e=2484&i=14&id=9327&utm_campaign=indeksy&utm_medium=download&utm_source=content",
    ),
    SampleEstimate(
        slug="csmeta-ohrannoe-televidenie-stadion",
        provider="csmeta",
        title="Системы охранного телевидения на стадионе",
        url="https://csmeta.ru/upload/iblock/75d/75db0455be6a3c930666ac39cecac854.xlsx",
    ),
    SampleEstimate(
        slug="csmeta-geologicheskie-izyskaniya",
        provider="csmeta",
        title="Смета на геологические изыскания",
        url="https://csmeta.ru/upload/iblock/d85/d859b69326fb67a2de4ed5ecc07e836a.xlsx",
    ),
)


def list_samples() -> list[dict[str, str]]:
    return [
        {
            "slug": item.slug,
            "provider": item.provider,
            "title": item.title,
            "url": item.url,
        }
        for item in SAMPLE_ESTIMATES
    ]


def download_samples(
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    slugs: list[str] | None = None,
) -> list[Path]:
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    selected = [item for item in SAMPLE_ESTIMATES if not slugs or item.slug in slugs]
    if not selected:
        raise ValueError("No sample estimates selected for download.")

    downloaded: list[Path] = []
    context = ssl.create_default_context()
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=context))
    opener.addheaders = [("User-Agent", "Mozilla/5.0 Codex Material Matcher")]

    for item in selected:
        parsed = urllib.parse.urlparse(item.url)
        suffix = Path(parsed.path).suffix.lower()
        if suffix not in {".xlsx", ".xls", ".xml", ".zip", ".gsf"}:
            suffix = ".xlsx"
        target = target_dir / f"{item.slug}{suffix}"
        with opener.open(item.url, timeout=60) as response:
            target.write_bytes(response.read())
        downloaded.append(target.resolve())

    return downloaded


def main() -> None:
    parser = argparse.ArgumentParser(description="Download public sample estimates from supported sites.")
    parser.add_argument("--list", action="store_true", help="List known sample estimate URLs")
    parser.add_argument("--download", nargs="*", metavar="SLUG", help="Download selected slugs; omit values to download all")
    parser.add_argument("--out-dir", default=str(DEFAULT_OUTPUT_DIR))
    args = parser.parse_args()

    if args.list:
        print(json.dumps(list_samples(), ensure_ascii=False, indent=2))
        return

    if args.download is not None:
        slugs = args.download or None
        result = download_samples(output_dir=args.out_dir, slugs=slugs)
        print(json.dumps([str(path) for path in result], ensure_ascii=False, indent=2))
        return

    parser.print_help()


if __name__ == "__main__":
    main()
