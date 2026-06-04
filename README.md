# 🎮 iso2god-pipeline

Pipeline de automação para converter jogos Xbox 360 de `.zip` → `.iso` → **GOD (Games on Demand)**, rodando em loop enquanto novos downloads chegam.

---

## Como funciona

O script monitora a pasta de downloads do seu cliente de torrent a cada ciclo. Quando detecta um `.zip` 100% baixado contendo um `.iso` dentro, executa o pipeline completo automaticamente:

```
jogo.zip (download completo)
    │
    ├─► Valida integridade do ZIP
    │
    ├─► Extrai jogo.iso → pasta temp
    │
    ├─► iso2god jogo.iso → HD externo (formato GOD)
    │
    ├─► 🗑️  Remove jogo.iso (temp extraído)
    ├─► 🗑️  Remove .iso residual do iso2god (se houver)
    │
    └─► Marca como processado → não processa novamente
```

O ciclo se repete em loop até que não haja mais arquivos pendentes.

---

## Pré-requisitos

- **Python 3.8+** — [python.org](https://www.python.org/downloads/)
  - Nenhuma dependência externa (usa apenas a stdlib)
- **iso2god-rs** — versão CLI do ISO2GOD
  - Baixe o `iso2god.exe` em: [github.com/iliazeus/iso2god-rs/releases](https://github.com/iliazeus/iso2god-rs/releases)
- **Windows** (script adaptado para caminhos e comportamento Windows)

---

## Instalação

```bash
# Clone o repositório
git clone https://github.com/seu-usuario/iso2god-pipeline.git
cd iso2god-pipeline

# Nenhum pip install necessário — só stdlib
```

Coloque o `iso2god.exe` em algum lugar fixo, como `C:\Tools\iso2god\iso2god.exe`.

---

## Configuração

Abra o `iso2god_pipeline.py` e edite as constantes no topo do arquivo:

```python
# Pasta onde o cliente de torrent salva os downloads
DOWNLOAD_DIR = Path(r"C:\Users\SeuUsuario\Downloads\Torrents")

# Pasta de destino no HD externo (onde os arquivos GOD ficarão)
OUTPUT_DIR = Path(r"E:\Xbox360\GOD")

# Caminho completo do executável iso2god.exe (iso2god-rs)
ISO2GOD_EXE = Path(r"C:\Tools\iso2god\iso2god.exe")

# Pasta temporária para extração dos .iso
TEMP_DIR = Path(r"C:\Temp\iso_pipeline")

# Intervalo entre varreduras (segundos)
POLL_INTERVAL = 60

# Threads para o iso2god (aumente se usar SSD)
ISO2GOD_THREADS = 1

# True = arquivo GOD menor | False = máxima compatibilidade
ISO2GOD_TRIM = False
```

> **Sobre `ISO2GOD_TRIM`:** A flag `--trim` remove espaço não utilizado do ISO, gerando um GOD menor. No entanto, alguns jogos com disco de instalação (ex: Watch Dogs Disco 1) podem quebrar com trim. Deixe `False` se não tiver certeza.

---

## Uso

```bash
python iso2god_pipeline.py
```

Para interromper: `Ctrl+C`

### Exemplo de saída

```
============================================================
🚀 iso2god_pipeline iniciado
   Downloads : C:\Users\Joao\Downloads\Torrents
   Output    : E:\Xbox360\GOD
   Temp      : C:\Temp\iso_pipeline
   Intervalo : 60s
============================================================
⚙️  Configuração validada com sucesso.

============================================================
🔄 Ciclo #1 — 04/06/2026 21:30:00
📂 3 ZIP(s) encontrado(s). Já processados: 0

────────────────────────────────────────────────────────────
🔍 Verificando: Halo3.zip
  ✅ Download completo: Halo3.zip
  📦 Extraindo 'Halo3.iso' → C:\Temp\iso_pipeline\Halo3.iso
  ✅ Extração concluída: Halo3.iso (6.84 GB)
  🎮 Convertendo: Halo3.iso
     iso2god: extracting ISO metadata
     iso2god: Title ID: 4D5307D1  Name: Halo 3
     iso2god: writing part files: 3/3
  ✅ Conversão concluída: Halo3
  🗑️  ISO extraído removido: Halo3.iso
  🎉 Pipeline concluído para: Halo3.zip

────────────────────────────────────────────────────────────
🔍 Verificando: GTA5.zip
  ⏳ Download ainda não concluído: GTA5.zip

📊 Ciclo #1 finalizado — convertidos: 1 | pendentes: 1
⏰ Próxima varredura em 60s...
```

---

## Detecção de download completo

O script usa três verificações em sequência para confirmar que um `.zip` está 100% baixado antes de processá-lo:

| Verificação | O que faz |
|---|---|
| **Marcadores de cliente** | Checa se existe `.!qb` (qBittorrent), `.!ut` (uTorrent) ou `.part` ao lado do arquivo |
| **Estabilidade de tamanho** | Lê o tamanho do arquivo, aguarda 5s e relê — se mudou, ainda está sendo escrito |
| **Integridade do ZIP** | Executa `testzip()` para validar os CRCs internos do arquivo |

---

## Estado persistente

O script salva os ZIPs já processados em `TEMP_DIR/processed.txt`. Isso significa que reiniciar o script **não reprocessa** arquivos que já foram convertidos com sucesso.

Se uma conversão falhar, o arquivo **não** é marcado como processado e será tentado novamente no próximo ciclo.

---

## Estrutura do projeto

```
iso2god-pipeline/
├── iso2god_pipeline.py   # Script principal
└── README.md
```

O arquivo `processed.txt` é gerado automaticamente em `TEMP_DIR` durante a execução.

---

## Solução de problemas

**`iso2god.exe não encontrado`**
Verifique se o caminho em `ISO2GOD_EXE` aponta para o executável correto. Baixe em [github.com/iliazeus/iso2god-rs/releases](https://github.com/iliazeus/iso2god-rs/releases).

**`DOWNLOAD_DIR não existe`**
O script valida os caminhos na inicialização. Certifique-se de que a pasta de downloads existe antes de rodar.

**ZIP aparece como incompleto mesmo após o download terminar**
Alguns clientes de torrent demoram alguns segundos para remover o arquivo `.!qb`/`.!ut`. O script detectará automaticamente no próximo ciclo.

**Conversão falhou, mas o ISO parece válido**
Tente rodar o iso2god manualmente para ver o erro completo:
```bash
iso2god.exe "C:\Temp\iso_pipeline\jogo.iso" "E:\Xbox360\GOD"
```

**Jogo quebrado após conversão com trim**
Defina `ISO2GOD_TRIM = False` e reconverta o jogo.

---

## Dependência externa

Este projeto usa o **[iso2god-rs](https://github.com/iliazeus/iso2god-rs)** de [iliazeus](https://github.com/iliazeus) como ferramenta de conversão — uma reescrita em Rust do iso2god original, com suporte a CLI nativo para Windows, Linux e macOS.

---

## Licença

MIT