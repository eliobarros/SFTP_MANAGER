import csv
import hashlib
import io
import os
import zipfile


def _detect_encoding(raw_bytes: bytes) -> str:
    """Detecta a codificação de uma amostra, usando latin-1 como fallback."""
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"

    try:
        import chardet

        encoding = chardet.detect(raw_bytes).get("encoding")
        if encoding:
            return encoding
    except ImportError:
        pass

    try:
        from charset_normalizer import from_bytes

        result = from_bytes(raw_bytes).best()
        if result:
            return result.encoding
    except ImportError:
        pass

    return "latin-1"


def _detect_delimiter(sample: str) -> str:
    try:
        return csv.Sniffer().sniff(sample, delimiters=";,").delimiter
    except csv.Error:
        return ";" if sample.count(";") >= sample.count(",") else ","


def _read_csv_header(zip_path: str, csv_name: str):
    with zipfile.ZipFile(zip_path, "r") as archive:
        with archive.open(csv_name) as raw_file:
            sample = raw_file.read(8192)
            if not sample:
                return None

            encoding = _detect_encoding(sample)
            try:
                sample_text = sample.decode(encoding, errors="replace")
            except LookupError:
                encoding = "latin-1"
                sample_text = sample.decode(encoding, errors="replace")

            raw_file.seek(0)
            with io.TextIOWrapper(
                raw_file, encoding=encoding, errors="replace", newline=""
            ) as text_file:
                delimiter = _detect_delimiter(sample_text)
                header = next(csv.reader(text_file, delimiter=delimiter), None)

    if not header:
        return None

    normalized_header = tuple(field.strip().lstrip("\ufeff") for field in header)
    return normalized_header, delimiter, encoding


def _csv_members(zip_path: str):
    with zipfile.ZipFile(zip_path, "r") as archive:
        return [name for name in archive.namelist() if name.lower().endswith(".csv")]


def _merge_csv(item, expected_header, output_writer, log_func):
    zip_path, csv_name, caminho_sftp, delimiter, encoding = item
    written = 0
    skipped = 0

    with zipfile.ZipFile(zip_path, "r") as archive:
        with archive.open(csv_name) as raw_file:
            with io.TextIOWrapper(
                raw_file, encoding=encoding, errors="replace", newline=""
            ) as text_file:
                reader = csv.reader(text_file, delimiter=delimiter)
                source_header = next(reader, None)
                if source_header is None:
                    return written

                normalized_header = tuple(
                    field.strip().lstrip("\ufeff") for field in source_header
                )
                if normalized_header != expected_header:
                    log_func(
                        f"Aviso: Cabeçalho mudou durante a união; arquivo ignorado: "
                        f"{os.path.basename(zip_path)}!{csv_name}"
                    )
                    return written

                for row in reader:
                    if not row:
                        continue
                    if len(row) != len(expected_header):
                        skipped += 1
                        continue
                    output_writer.writerow(row + [caminho_sftp])
                    written += 1

    if skipped:
        log_func(
            f"Aviso: {skipped} linha(s) com quantidade de campos diferente do cabeçalho "
            f"foram ignoradas em {os.path.basename(zip_path)}!{csv_name}"
        )
    return written


def process_merge(download_items, output_dir, log_func):
    """Une CSVs somente quando seus cabeçalhos têm os mesmos campos e na mesma ordem."""
    groups = {}
    for item in download_items:
        key = (item["indicadores"], item["tipo"], item["subtipo"])
        groups.setdefault(key, []).append(
            (item["local_path"], item.get("caminho_sftp", item["local_path"]))
        )

    log_func(f"Iniciando união de {len(download_items)} arquivos em {len(groups)} grupos...")

    for key, paths in groups.items():
        inds, tipo, subtipo = key
        safe_inds = str(inds).replace(",", "_") if inds else "SEM_IND"
        base_name = f"UNIFICADO_{safe_inds}_{tipo}_{subtipo}".upper()
        schemas = {}

        for zip_path, caminho_sftp in paths:
            if not os.path.exists(zip_path):
                log_func(f"Aviso: Arquivo não encontrado, ignorado: {zip_path}")
                continue

            try:
                csv_names = _csv_members(zip_path)
            except (OSError, zipfile.BadZipFile) as error:
                log_func(f"Aviso: Falha ao abrir ZIP {os.path.basename(zip_path)}: {error}")
                continue

            for csv_name in csv_names:
                try:
                    detected = _read_csv_header(zip_path, csv_name)
                except (OSError, UnicodeError, csv.Error, zipfile.BadZipFile) as error:
                    log_func(
                        f"Aviso: Falha ao ler cabeçalho de "
                        f"{os.path.basename(zip_path)}!{csv_name}: {error}"
                    )
                    continue

                if detected is None:
                    log_func(f"Aviso: CSV vazio ou sem cabeçalho ignorado: {csv_name}")
                    continue

                header, delimiter, encoding = detected
                schemas.setdefault(header, []).append(
                    (zip_path, csv_name, caminho_sftp, delimiter, encoding)
                )

        if not schemas:
            log_func(f"Aviso: Nenhum CSV válido no grupo {safe_inds} | {tipo} | {subtipo}")
            continue

        multiple_schemas = len(schemas) > 1
        for header, csv_items in schemas.items():
            schema_suffix = ""
            if multiple_schemas:
                signature = "\x1f".join(header).encode("utf-8")
                schema_suffix = f"_LAYOUT_{hashlib.sha256(signature).hexdigest()[:8].upper()}"

            target_name = f"{base_name}{schema_suffix}.CSV"
            target_path = os.path.join(output_dir, target_name)
            output_encoding = csv_items[0][4]
            output_delimiter = csv_items[0][3]
            total_written = 0

            log_func(
                f"Unificando grupo: {safe_inds} | {tipo} | {subtipo} "
                f"| {len(csv_items)} arquivo(s) | {len(header)} campo(s) "
                f"-> {target_name}"
            )

            try:
                with open(
                    target_path,
                    "w",
                    encoding=output_encoding,
                    errors="replace",
                    newline="",
                ) as output_file:
                    output_writer = csv.writer(
                        output_file,
                        delimiter=output_delimiter,
                        lineterminator="\n",
                    )
                    output_writer.writerow(list(header) + ["caminho_arquivo"])

                    for item in csv_items:
                        try:
                            total_written += _merge_csv(
                                item, header, output_writer, log_func
                            )
                        except (OSError, UnicodeError, csv.Error, zipfile.BadZipFile) as error:
                            log_func(
                                f"Aviso: Falha ao unir {os.path.basename(item[0])}!"
                                f"{item[1]}: {error}"
                            )

                log_func(f"Arquivo criado: {target_name} ({total_written} registro(s))")
            except OSError as error:
                log_func(f"Erro ao criar arquivo unificado {target_name}: {error}")

    log_func("--- União concluída ---")
