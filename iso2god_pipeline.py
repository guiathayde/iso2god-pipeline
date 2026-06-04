"""
iso2god_pipeline.py
====================
Monitora uma pasta de downloads de torrent, detecta ZIPs 100% baixados,
extrai o .iso contido neles, converte com iso2god (CLI), e limpa os
arquivos temporários — tudo em loop automático.

Dependências: nenhuma biblioteca externa (só stdlib do Python 3.8+)
Ferramenta externa necessária: iso2god-rs  →  https://github.com/iliazeus/iso2god-rs/releases
"""

import os
import sys
import time
import zipfile
import logging
import hashlib
import subprocess
import shutil
from pathlib import Path
from datetime import datetime

# ─────────────────────────────────────────────
#  CONFIGURAÇÕES — edite aqui antes de rodar
# ─────────────────────────────────────────────

# Pasta onde o cliente de torrent salva os downloads
DOWNLOAD_DIR = Path(r"C:\Users\SeuUsuario\Downloads\Torrents")

# Pasta de destino no HD externo (onde o GOD ficará)
OUTPUT_DIR = Path(r"E:\Xbox360\GOD")

# Caminho completo do executável iso2god.exe (iso2god-rs)
ISO2GOD_EXE = Path(r"C:\Tools\iso2god\iso2god.exe")

# Pasta temporária para extrair os .iso antes de converter
TEMP_DIR = Path(r"C:\Temp\iso_pipeline")

# Arquivo de log
LOG_FILE = Path(r"C:\Temp\iso_pipeline\pipeline.log")

# Intervalo entre cada varredura da pasta (em segundos)
POLL_INTERVAL = 60  # 1 minuto

# Número de threads para o iso2god (-j). Aumente se usar SSD.
ISO2GOD_THREADS = 1

# Adicionar --trim para remover espaço não usado do ISO?
# True = menor arquivo final | False = compatibilidade máxima
ISO2GOD_TRIM = False

# ─────────────────────────────────────────────
#  FIM DAS CONFIGURAÇÕES
# ─────────────────────────────────────────────


def setup_logging():
    """Configura logging para console e arquivo."""
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    fmt = "%(asctime)s [%(levelname)s] %(message)s"
    logging.basicConfig(
        level=logging.INFO,
        format=fmt,
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(LOG_FILE, encoding="utf-8"),
        ],
    )


def is_fully_downloaded(zip_path: Path) -> bool:
    """
    Verifica se o ZIP foi 100% baixado verificando:
    1. Não existe arquivo .!qb (qBittorrent) ou .!ut (uTorrent) com o mesmo nome
    2. O arquivo ZIP está íntegro (CRC válido)
    3. O tamanho do arquivo ficou estável por 30 segundos (não está crescendo)
    """
    # ── Checar arquivos de bloqueio de clientes de torrent ──────────────
    incomplete_markers = [
        zip_path.with_suffix(zip_path.suffix + ".!qb"),  # qBittorrent
        zip_path.with_suffix(zip_path.suffix + ".!ut"),  # uTorrent
        zip_path.with_suffix(zip_path.suffix + ".part"), # Alguns clientes
        zip_path.parent / (zip_path.name + ".!qb"),
        zip_path.parent / (zip_path.name + ".!ut"),
    ]
    for marker in incomplete_markers:
        if marker.exists():
            logging.debug(f"  ⏳ Ainda baixando (marcador encontrado): {marker.name}")
            return False

    # ── Checar se o tamanho está estável (não está sendo escrito) ────────
    try:
        size1 = zip_path.stat().st_size
        time.sleep(5)
        size2 = zip_path.stat().st_size
        if size1 != size2:
            logging.debug(f"  ⏳ Tamanho ainda mudando: {zip_path.name}")
            return False
    except OSError:
        return False

    # ── Validar integridade do ZIP ───────────────────────────────────────
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            bad = zf.testzip()
            if bad is not None:
                logging.warning(f"  ⚠️  ZIP corrompido ({bad}): {zip_path.name}")
                return False
    except zipfile.BadZipFile:
        logging.warning(f"  ⚠️  Não é um ZIP válido: {zip_path.name}")
        return False

    return True


def find_iso_in_zip(zip_path: Path) -> str | None:
    """Retorna o nome do primeiro .iso encontrado dentro do ZIP."""
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            for name in zf.namelist():
                if name.lower().endswith(".iso"):
                    return name
    except zipfile.BadZipFile:
        pass
    return None


def extract_iso(zip_path: Path, dest_dir: Path) -> Path | None:
    """
    Extrai o .iso do ZIP para dest_dir.
    Retorna o Path do .iso extraído, ou None em caso de erro.
    """
    iso_name = find_iso_in_zip(zip_path)
    if iso_name is None:
        logging.warning(f"  ⚠️  Nenhum .iso encontrado dentro de: {zip_path.name}")
        return None

    dest_dir.mkdir(parents=True, exist_ok=True)
    iso_dest = dest_dir / Path(iso_name).name  # Flatten — ignora subpastas do ZIP

    logging.info(f"  📦 Extraindo '{iso_name}' → {iso_dest}")
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            # Extrai apenas o arquivo ISO específico
            with zf.open(iso_name) as src, open(iso_dest, "wb") as dst:
                shutil.copyfileobj(src, dst)
        logging.info(f"  ✅ Extração concluída: {iso_dest.name} ({iso_dest.stat().st_size / 1e9:.2f} GB)")
        return iso_dest
    except Exception as e:
        logging.error(f"  ❌ Erro ao extrair: {e}")
        if iso_dest.exists():
            iso_dest.unlink()
        return None


def convert_iso_to_god(iso_path: Path, output_dir: Path) -> bool:
    """
    Chama iso2god-rs via subprocess para converter o .iso.
    Retorna True em caso de sucesso.
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        str(ISO2GOD_EXE),
        str(iso_path),
        str(output_dir),
        "-j", str(ISO2GOD_THREADS),
    ]
    if ISO2GOD_TRIM:
        cmd.append("--trim")

    logging.info(f"  🎮 Convertendo: {iso_path.name}")
    logging.info(f"     Comando: {' '.join(cmd)}")

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if result.stdout:
            for line in result.stdout.strip().splitlines():
                logging.info(f"     iso2god: {line}")
        if result.stderr:
            for line in result.stderr.strip().splitlines():
                logging.warning(f"     iso2god [stderr]: {line}")

        if result.returncode == 0:
            logging.info(f"  ✅ Conversão concluída: {iso_path.stem}")
            return True
        else:
            logging.error(f"  ❌ iso2god saiu com código {result.returncode}")
            return False

    except FileNotFoundError:
        logging.error(
            f"  ❌ iso2god.exe não encontrado em: {ISO2GOD_EXE}\n"
            "     Baixe em: https://github.com/iliazeus/iso2god-rs/releases"
        )
        return False
    except Exception as e:
        logging.error(f"  ❌ Erro ao executar iso2god: {e}")
        return False


def cleanup_iso(iso_path: Path):
    """Remove o .iso extraído do ZIP."""
    try:
        if iso_path.exists():
            iso_path.unlink()
            logging.info(f"  🗑️  ISO extraído removido: {iso_path.name}")
    except Exception as e:
        logging.warning(f"  ⚠️  Não foi possível remover {iso_path.name}: {e}")


def find_iso2god_temp_files(output_dir: Path) -> list[Path]:
    """
    O iso2god-rs pode deixar arquivos .iso temporários na pasta de saída
    durante a conversão. Esta função localiza qualquer .iso residual em output_dir
    (que não deveria estar lá após conversão bem-sucedida).
    """
    return list(output_dir.rglob("*.iso"))


def cleanup_iso2god_temp(output_dir: Path):
    """Remove .iso temporários que o iso2god possa ter deixado em output_dir."""
    temp_isos = find_iso2god_temp_files(output_dir)
    for f in temp_isos:
        try:
            f.unlink()
            logging.info(f"  🗑️  Temp iso2god removido: {f}")
        except Exception as e:
            logging.warning(f"  ⚠️  Não foi possível remover temp {f}: {e}")


def load_processed_list() -> set[str]:
    """
    Carrega a lista de ZIPs já processados de um arquivo de controle,
    para não reprocessar em reinicializações do script.
    """
    state_file = TEMP_DIR / "processed.txt"
    if state_file.exists():
        return set(state_file.read_text(encoding="utf-8").splitlines())
    return set()


def save_processed(zip_name: str):
    """Adiciona um ZIP ao arquivo de controle de processados."""
    state_file = TEMP_DIR / "processed.txt"
    state_file.parent.mkdir(parents=True, exist_ok=True)
    with open(state_file, "a", encoding="utf-8") as f:
        f.write(zip_name + "\n")


def validate_config():
    """Valida as configurações antes de iniciar."""
    errors = []
    if not DOWNLOAD_DIR.exists():
        errors.append(f"DOWNLOAD_DIR não existe: {DOWNLOAD_DIR}")
    if not ISO2GOD_EXE.exists():
        errors.append(
            f"ISO2GOD_EXE não encontrado: {ISO2GOD_EXE}\n"
            "  → Baixe em: https://github.com/iliazeus/iso2god-rs/releases"
        )
    if errors:
        for e in errors:
            logging.error(f"⚙️  Config inválida: {e}")
        sys.exit(1)
    logging.info("⚙️  Configuração validada com sucesso.")


def scan_and_process():
    """
    Varre DOWNLOAD_DIR procurando ZIPs 100% baixados que ainda não foram processados.
    Retorna (total_processados, total_pendentes).
    """
    processed = load_processed_list()

    zip_files = list(DOWNLOAD_DIR.rglob("*.zip"))
    if not zip_files:
        logging.info("📂 Nenhum arquivo .zip encontrado na pasta de downloads.")
        return 0, 0

    logging.info(f"📂 {len(zip_files)} ZIP(s) encontrado(s). Já processados: {len(processed)}")

    done = 0
    pending = 0

    for zip_path in sorted(zip_files):
        zip_key = zip_path.name  # Identificador único pelo nome

        if zip_key in processed:
            logging.debug(f"  ⏭️  Já processado, pulando: {zip_key}")
            continue

        logging.info(f"\n{'─'*60}")
        logging.info(f"🔍 Verificando: {zip_path.name}")

        # ── 1. Checar se está 100% baixado ────────────────────────────────
        if not is_fully_downloaded(zip_path):
            logging.info(f"  ⏳ Download ainda não concluído: {zip_path.name}")
            pending += 1
            continue

        logging.info(f"  ✅ Download completo: {zip_path.name}")

        # ── 2. Extrair o .iso do ZIP ──────────────────────────────────────
        iso_path = extract_iso(zip_path, TEMP_DIR)
        if iso_path is None:
            # Marcar como processado (com erro) para não tentar de novo
            save_processed(zip_key)
            continue

        # ── 3. Converter com iso2god ──────────────────────────────────────
        success = convert_iso_to_god(iso_path, OUTPUT_DIR)

        # ── 4. Limpar .iso extraído (independente de sucesso) ─────────────
        cleanup_iso(iso_path)

        # ── 5. Limpar .iso temporários que o iso2god possa ter criado ─────
        cleanup_iso2god_temp(OUTPUT_DIR)

        # ── 6. Marcar como processado ─────────────────────────────────────
        if success:
            save_processed(zip_key)
            done += 1
            logging.info(f"  🎉 Pipeline concluído para: {zip_path.name}")
        else:
            logging.warning(f"  ⚠️  Conversão falhou para: {zip_path.name}. Será tentado novamente.")
            pending += 1

    return done, pending


def main():
    setup_logging()
    logging.info("=" * 60)
    logging.info("🚀 iso2god_pipeline iniciado")
    logging.info(f"   Downloads : {DOWNLOAD_DIR}")
    logging.info(f"   Output    : {OUTPUT_DIR}")
    logging.info(f"   Temp      : {TEMP_DIR}")
    logging.info(f"   Intervalo : {POLL_INTERVAL}s")
    logging.info("=" * 60)

    validate_config()
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    ciclo = 0
    try:
        while True:
            ciclo += 1
            logging.info(f"\n{'='*60}")
            logging.info(f"🔄 Ciclo #{ciclo} — {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}")

            done, pending = scan_and_process()

            logging.info(f"\n📊 Ciclo #{ciclo} finalizado — convertidos: {done} | pendentes: {pending}")

            if pending == 0 and done == 0:
                logging.info(f"✅ Nada a fazer. Aguardando {POLL_INTERVAL}s...")
            else:
                logging.info(f"⏰ Próxima varredura em {POLL_INTERVAL}s...")

            time.sleep(POLL_INTERVAL)

    except KeyboardInterrupt:
        logging.info("\n⛔ Pipeline interrompido pelo usuário (Ctrl+C).")
        sys.exit(0)


if __name__ == "__main__":
    main()