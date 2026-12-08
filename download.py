import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from sftp_client import DownloadCancelled, SFTPClient


class DownloadItemControl:
    """Eventos independentes para pausar ou cancelar um arquivo."""

    def __init__(self):
        self.pause_event = threading.Event()
        self.cancel_event = threading.Event()


class SFTPConnectionManager:
    """Limita as sessões SFTP simultâneas e acompanha as vagas em uso."""

    def __init__(self, max_connections):
        self.limit = max(1, int(max_connections))
        self._semaphore = threading.BoundedSemaphore(self.limit)
        self._lock = threading.Lock()
        self._active = 0

    def acquire(self):
        self._semaphore.acquire()
        with self._lock:
            self._active += 1

    def release(self):
        with self._lock:
            self._active = max(0, self._active - 1)
        self._semaphore.release()

    @property
    def active(self):
        with self._lock:
            return self._active

def download_files(
    cfg,
    caminhos,
    destino,
    log=None,
    progress_cb=None,
    transfer_progress_cb=None,
    pause_event=None,
    max_connections=1,
    stats_cb=None,
    item_progress_cb=None,
    item_controls=None,
    segments_per_file=1,
    retries=2,
):
    total = len(caminhos)
    erros = []
    failure_exceptions = []
    downloaded_paths = []
    state_lock = threading.Lock()
    active_connections = 0
    transferred_total = 0
    speed_started = time.monotonic()
    connection_manager = SFTPConnectionManager(max_connections)
    active_by_file = {}
    item_controls = item_controls or {}

    class CombinedPauseEvent:
        def __init__(self, global_event, item_event):
            self.global_event = global_event
            self.item_event = item_event

        def is_set(self):
            return (self.global_event is not None and self.global_event.is_set()) or self.item_event.is_set()

        def should_return(self):
            return self.global_event is not None and self.global_event.is_set()

    def report_item(caminho, local_path, status, transferred=0, total_bytes=0, speed=0.0, connections=None):
        if item_progress_cb:
            if connections is None:
                with state_lock:
                    connections = active_by_file.get(caminho, 0)
            item_progress_cb(
                caminho, local_path, status, transferred, total_bytes,
                speed, connections
            )

    def download_segmented(caminho, local_path, pause_signal, cancel_signal, index, nome):
        nonlocal active_connections
        if log:
            log(f"[{index}/{total}] Iniciando {nome} em {segments_per_file} seções paralelas")
        probe = SFTPClient(cfg)
        connection_manager.acquire()
        with state_lock:
            active_connections = connection_manager.active
            active_by_file[caminho] = active_by_file.get(caminho, 0) + 1
        try:
            probe.connect()
            remote_size = probe.remote_size(caminho)
        finally:
            probe.close()
            connection_manager.release()
            with state_lock:
                active_connections = connection_manager.active
                active_by_file[caminho] = max(0, active_by_file.get(caminho, 1) - 1)

        count = max(1, min(int(segments_per_file), remote_size or 1))
        base = local_path + ".part"
        segment_paths = [f"{base}.{part:04d}" for part in range(count)]
        segment_lengths = []
        for part in range(count):
            start = remote_size * part // count
            end = remote_size * (part + 1) // count
            segment_lengths.append((start, end - start))

        # Converte um .part legado (download de uma única conexão) para as
        # partes independentes usadas pelo modo segmentado.
        if os.path.exists(base) and not any(os.path.exists(path) for path in segment_paths):
            legacy_size = min(os.path.getsize(base), remote_size)
            with open(base, "rb") as legacy:
                for part, (start, length) in enumerate(segment_lengths):
                    available = max(0, min(length, legacy_size - start))
                    if available:
                        legacy.seek(start)
                        with open(segment_paths[part], "wb") as segment:
                            remaining = available
                            while remaining:
                                block = legacy.read(min(1024 * 1024, remaining))
                                if not block:
                                    break
                                segment.write(block)
                                remaining -= len(block)
            os.remove(base)

        progress_lock = threading.Lock()
        segment_transferred = [os.path.getsize(path) if os.path.exists(path) else 0 for path in segment_paths]
        started = time.monotonic()
        last_total = sum(segment_transferred)
        last_speed_time = started
        smoothed_speed = 0.0
        paused = False

        def segment_worker(part):
            nonlocal paused, active_connections
            start, length = segment_lengths[part]
            client = SFTPClient(cfg)
            connection_manager.acquire()
            with state_lock:
                active_connections = connection_manager.active
                active_by_file[caminho] = active_by_file.get(caminho, 0) + 1
            try:
                client.connect()

                def segment_progress(value, _length):
                    nonlocal last_total, last_speed_time, transferred_total, smoothed_speed
                    now = time.monotonic()
                    with progress_lock:
                        previous = segment_transferred[part]
                        segment_transferred[part] = value
                        transferred = sum(segment_transferred)
                        delta = max(0, transferred - last_total)
                        elapsed = max(now - last_speed_time, 0.001)
                        last_total = transferred
                        last_speed_time = now
                        instant_speed = delta / elapsed if delta else 0.0
                        if delta:
                            smoothed_speed = instant_speed if not smoothed_speed else (smoothed_speed * 0.7 + instant_speed * 0.3)
                    with state_lock:
                        transferred_total += delta
                    report_item(caminho, local_path, "Baixando", transferred, remote_size, smoothed_speed)
                    report_stats()

                value, was_paused = client.download_range(
                    caminho, segment_paths[part], start, length,
                    callback=segment_progress,
                    pause_event=pause_signal,
                    cancel_event=cancel_signal,
                )
                with progress_lock:
                    segment_transferred[part] = value
                if was_paused:
                    paused = True
            finally:
                client.close()
                connection_manager.release()
                with state_lock:
                    active_connections = connection_manager.active
                    active_by_file[caminho] = max(0, active_by_file.get(caminho, 1) - 1)

        workers = min(count, max(1, connection_manager.limit))
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="sftp-segment") as pool:
            futures = [pool.submit(segment_worker, part) for part in range(count)]
            for future in futures:
                future.result()
        if paused or pause_signal.is_set():
            return sum(segment_transferred), remote_size, True
        if sum(segment_transferred) != remote_size:
            raise IOError("As seções não totalizaram o tamanho remoto esperado")
        with open(base, "wb") as assembled:
            for path in segment_paths:
                with open(path, "rb") as segment:
                    while True:
                        block = segment.read(1024 * 1024)
                        if not block:
                            break
                        assembled.write(block)
        os.replace(base, local_path)
        for path in segment_paths:
            if os.path.exists(path):
                os.remove(path)
        report_item(caminho, local_path, "Conferido", remote_size, remote_size, 0.0)
        return remote_size, remote_size, False

    def report_stats():
        if stats_cb:
            elapsed = max(time.monotonic() - speed_started, 0.001)
            with state_lock:
                speed = transferred_total / elapsed
                connections = active_connections
            stats_cb(speed, connections)

    def one_file(index, caminho):
        nonlocal active_connections, transferred_total
        nome = os.path.basename(caminho)
        local_path = os.path.join(destino, nome)
        if progress_cb:
            progress_cb(index, total, nome)

        last_error = None
        for attempt in range(retries + 1):
            control = item_controls.get(caminho)
            item_pause = control.pause_event if control else threading.Event()
            item_cancel = control.cancel_event if control else threading.Event()
            if item_cancel.is_set():
                report_item(caminho, local_path, "Cancelado", 0, 0, 0.0)
                return "cancelled", local_path, None
            if (pause_event is not None and pause_event.is_set()) or item_pause.is_set():
                return "paused", local_path, None
            file_size = 0
            if int(segments_per_file) > 1:
                try:
                    report_item(caminho, local_path, "Baixando")
                    result = download_segmented(
                        caminho, local_path,
                        CombinedPauseEvent(pause_event, item_pause),
                        item_cancel, index, nome,
                    )
                    transferred, file_size, was_paused = result
                    if was_paused:
                        report_item(caminho, local_path, "Pausado", transferred, file_size, 0.0)
                        return "paused", local_path, None
                    return "ok", local_path, None
                except DownloadCancelled:
                    for part in range(max(1, int(segments_per_file))):
                        segment_path = f"{local_path}.part.{part:04d}"
                        if os.path.exists(segment_path):
                            os.remove(segment_path)
                    report_item(caminho, local_path, "Cancelado", 0, file_size, 0.0)
                    return "cancelled", local_path, None
                except Exception as exc:
                    last_error = exc
                    if log:
                        log(f"Tentativa {attempt + 1}/{retries + 1} falhou para {nome}: {exc}")
                    continue
            client = SFTPClient(cfg)
            connection_manager.acquire()
            with state_lock:
                active_connections = connection_manager.active
                active_by_file[caminho] = active_by_file.get(caminho, 0) + 1
            report_stats()
            file_size = 0
            file_started = time.monotonic()
            smoothed_file_speed = 0.0
            try:
                report_item(caminho, local_path, "Baixando")
                client.connect()

                def on_transfer_progress(bytes_transferred, total_bytes):
                    nonlocal file_size
                    nonlocal transferred_total
                    nonlocal smoothed_file_speed
                    file_size = total_bytes
                    previous_bytes = getattr(on_transfer_progress, "last_bytes", None)
                    previous_time = getattr(on_transfer_progress, "last_time", None)
                    now = time.monotonic()
                    with state_lock:
                        if previous_bytes is not None:
                            transferred_total += max(0, bytes_transferred - previous_bytes)
                    if transfer_progress_cb:
                        transfer_progress_cb(index, total, nome, bytes_transferred, total_bytes)
                    if previous_bytes is None or previous_time is None:
                        current_speed = 0.0
                    else:
                        elapsed = max(now - previous_time, 0.001)
                        instant_speed = max(0, bytes_transferred - previous_bytes) / elapsed
                        smoothed_file_speed = instant_speed if not smoothed_file_speed else (smoothed_file_speed * 0.7 + instant_speed * 0.3)
                        current_speed = smoothed_file_speed
                    on_transfer_progress.last_bytes = bytes_transferred
                    on_transfer_progress.last_time = now
                    report_item(caminho, local_path, "Baixando", bytes_transferred, total_bytes, current_speed)
                    report_stats()

                if hasattr(client, "download_resumable"):
                    result = client.download_resumable(
                        caminho, local_path,
                        callback=on_transfer_progress if transfer_progress_cb or stats_cb else None,
                        pause_event=CombinedPauseEvent(pause_event, item_pause),
                        cancel_event=item_cancel,
                    )
                    _, file_size, paused = result
                    if paused:
                        report_item(caminho, local_path, "Pausado", os.path.getsize(local_path + ".part") if os.path.exists(local_path + ".part") else 0, file_size)
                        return "paused", local_path, None
                else:
                    # Compatibilidade com clientes/mocks antigos.
                    client.download(caminho, local_path, callback=on_transfer_progress if transfer_progress_cb else None)

                report_item(caminho, local_path, "Conferindo", file_size, file_size, 0.0)
                if file_size and os.path.exists(local_path) and os.path.getsize(local_path) != file_size:
                    raise IOError(f"tamanho local {os.path.getsize(local_path)} != esperado {file_size}")
                if transfer_progress_cb:
                    transfer_progress_cb(index, total, nome, file_size or 1, file_size or 1)
                report_item(caminho, local_path, "Conferido", file_size, file_size, 0.0)
                if log:
                    log(f"[{index}/{total}] Baixado: {nome}")
                return "ok", local_path, None
            except DownloadCancelled:
                partial_path = local_path + ".part"
                if os.path.exists(partial_path):
                    os.remove(partial_path)
                report_item(caminho, local_path, "Cancelado", 0, file_size, 0.0)
                return "cancelled", local_path, None
            except Exception as exc:
                last_error = exc
                if log:
                    log(f"Tentativa {attempt + 1}/{retries + 1} falhou para {nome}: {exc}")
            finally:
                client.close()
                connection_manager.release()
                with state_lock:
                    active_connections = connection_manager.active
                    active_by_file[caminho] = max(0, active_by_file.get(caminho, 1) - 1)
                report_stats()
        report_item(caminho, local_path, "Falhou", 0, file_size, 0.0)
        return "error", local_path, last_error

    workers = max(1, min(connection_manager.limit, total or 1))
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="sftp-download") as pool:
        futures = [pool.submit(one_file, i, caminho) for i, caminho in enumerate(caminhos, start=1)]
        for future in as_completed(futures):
            status, path, error = future.result()
            if status == "ok":
                downloaded_paths.append(path)
            elif status == "error":
                erros.append(f"{os.path.basename(path)}: {error}")
                failure_exceptions.append(error)
            elif status == "cancelled":
                if item_progress_cb:
                    item_progress_cb(path, path, "Cancelado", 0, 0, 0.0, connection_manager.active)

    report_stats()
    if pause_event is not None and pause_event.is_set():
        if log:
            log("Download pausado. Arquivos parciais foram preservados em .part")
        return downloaded_paths

    if erros:
        if len(erros) == 1 and total == 1:
            raise failure_exceptions[0] or Exception(erros[0])
        raise Exception("Alguns arquivos falharam:\n" + "\n".join(erros))

    if log:
        log("Download concluído")

    return downloaded_paths
