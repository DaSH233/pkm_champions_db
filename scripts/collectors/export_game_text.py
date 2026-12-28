"""Extract localized game text and prepare CSV inputs for the Champions table tools."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts import locales

LANGUAGES = tuple(locales.LANGUAGES)
TABLES = (("moves", "wazaname", "wazainfo_syn"), ("items", "itemname", "iteminfo_syn"),
          ("abilities", "tokusei", "tokuseiinfo_syn"))


def bundles(game):
    catalog = (game / "catalog.json").read_bytes()
    records = json.loads(catalog)["_records"]
    index = {row["assetBundleName"]: row for row in records}
    sizes = defaultdict(list)
    for path in (game / "assets/AssetAssistant/syn").glob("*/*"):
        if path.is_file():
            sizes[path.stat().st_size].append(path)
    return catalog, index, sizes


def read_bundle(record, sizes):
    matches = sizes[record["size"]]
    if len(matches) != 1:
        raise ValueError(f"Expected one bundle for {record['assetBundleName']}, found {len(matches)}")
    with matches[0].open("rb") as source:
        source.seek(record["offsetInBytes"])
        return source.read()


def extract(game, output, inspect=False):
    import UnityPy

    catalog, index, sizes = bundles(game)
    if inspect:
        for name, record in index.items():
            if name.startswith(("ms/", "clientmd/")):
                print(name, record["size"], len(sizes[record["size"]]))
    bundles_hash = {}
    for language in ("monsname", *LANGUAGES):
        record = index[f"ms/{language}"]
        raw = read_bundle(record, sizes)
        bundles_hash[language] = sha256(raw).hexdigest()
        bundle = UnityPy.load(raw)
        if inspect:
            print(language, Counter(obj.type.name for obj in bundle.objects), list(bundle.container)[:12])
            continue
        if language == "monsname":
            # Every locale uses the same m_Name in this shared bundle.
            species = {
                code: bundle.container[
                    f"assets/messagestudio/convertfiles/{code}/monsname_syn.asset"
                ].read_typetree()["mSDataSet"]
                for code in LANGUAGES
            }
            continue
        tables = {}
        for obj in bundle.objects:
            if obj.type.name == "MonoBehaviour":
                data = obj.read_typetree()
                if data["m_Name"] in tables:
                    raise ValueError(f"Duplicate dataset in {language}: {data['m_Name']}")
                tables[data["m_Name"]] = data["mSDataSet"]
        if not tables:
            raise ValueError(f"No text datasets in {language}")
        tables["monsname_syn"] = species[language]
        output.mkdir(exist_ok=True, parents=True)
        (output / f"{language}.json").write_text(json.dumps(tables, ensure_ascii=False), encoding="utf-8")
        print(language, len(tables))
    if not inspect:
        metadata = dict(source=game.name, catalog_sha256=sha256(catalog).hexdigest(), bundles_sha256=bundles_hash)
        (output / "source.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


def read_languages(folder):
    return {lang: json.loads((folder / f"{lang}.json").read_bytes()) for lang in LANGUAGES}


def texts(rows):
    result = {row["LabelName"]: row["OriginalText"] for row in rows}
    if len(result) != len(rows):
        raise ValueError("Duplicate text label")
    return result


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(path.name, len(rows))


def export_csv(output):
    languages = read_languages(output)
    sch = languages["sch"]
    species = {lang: texts(data["monsname_syn"]) for lang, data in languages.items()}
    write_csv(output / "pokemon_names.csv", [
        {"id": key.split("_")[-1], **{f"name_{lang}": table[key] for lang, table in species.items()}}
        for key in species["sch"]])
    for group, names, infos in TABLES:
        names_by_lang = {lang: texts(data[names]) for lang, data in languages.items()}
        descriptions = {lang: texts(data[infos]) for lang, data in languages.items()}
        rows = []
        for row in sch[names]:
            key = row["LabelName"]
            number = key.split("_")[-1]
            rows.append({"id": number, **{f"name_{k}": v[key] for k, v in names_by_lang.items()},
                         **{f"description_{k}": v.get(f"{infos.upper()}_{number}", "")
                            for k, v in descriptions.items()}})
        write_csv(output / f"{group}.csv", rows)
    variants = {lang: texts(data["wazainfo_syn"]) for lang, data in languages.items()}
    write_csv(output / "move_description_variants.csv", [
        dict(id=key.split("_")[2], label_name=key,
             **{f"description_{k}": v[key] for k, v in variants.items()})
        for key in variants["sch"] if key.count("_") == 3])
    write_csv(output / "text_templates.csv", [
        dict(language=lang, dataset=key, index=x["Index"], label_name=x["LabelName"],
             label_hash=x["LabelHash"], original_text=x["OriginalText"],
             text_infos_json=json.dumps(x["TextInfos"], ensure_ascii=False))
        for lang, data in languages.items() for key in ("btl_set", "btl_std", "btl_attack_syn") for x in data[key]])
    tickets = {lang: texts(data["item_ticket"]) for lang, data in languages.items()}
    info = {lang: texts(data["item_ticket_info"]) for lang, data in languages.items()}
    write_csv(output / "tickets.csv", [
        {"id": label.split("_")[-1], **{f"name_{k}": v[label] for k, v in tickets.items()},
         **{f"description_{k}": v.get(label.replace("ticket_", "ticket_info_"), "")
            for k, v in info.items()}}
        for label in tickets["sch"] if re.fullmatch("item_ticket_[0-9]+", label)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path, help="Extracted version folder containing catalog.json")
    parser.add_argument("--output", type=Path, help="Default: GAME/text_data_export")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--inspect", action="store_true", help="Show bundle diagnostics without writing files")
    mode.add_argument("--csv-only", action="store_true", help="Reuse JSON files in the output directory")
    args = parser.parse_args()
    output = args.output or args.game / "text_data_export"
    if not args.csv_only:
        extract(args.game, output, args.inspect)
    if not args.inspect:
        export_csv(output)


if __name__ == "__main__":
    main()
