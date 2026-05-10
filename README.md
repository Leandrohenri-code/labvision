# LabVision

![Versao](https://img.shields.io/badge/Versao-1.0.0-blue)
![Plataforma](https://img.shields.io/badge/Plataforma-Windows-lightgrey?logo=windows)
![Licenca](https://img.shields.io/badge/Licenca-Proprietaria-red)
![Status](https://img.shields.io/badge/Status-Em%20uso%20ativo-brightgreen)

Ferramenta de classificação visual de plasma sanguíneo para uso laboratorial. A aplicação analisa a cor do plasma em tubos de coleta via câmera ou imagem estática e classifica automaticamente entre seis condições clínicas, com base em scoring HSV calibrado por literatura científica e um modelo de aprendizado de máquina que melhora conforme o laboratório confirma diagnósticos.

Distribuída como executável Windows (.exe) com interface web embutida — sem necessidade de instalar Python, Node ou qualquer dependência.

## O que o sistema detecta

| Condição | Aparência visual | Referência clínica |
|---|---|---|
| **Normal** | Amarelo-palha claro | CLSI C56; ACS Omega 2021 |
| **Lipemia** | Branco leitoso/turvo | PMC3936974; PMC10197190 |
| **Icterícia** | Amarelo intenso | PMC8567001; StatPearls NBK544252 |
| **Hemólise** | Rosa/avermelhado | PMC8145753; MDPI Diagnostics 2023 |
| **Metahemoglobinemia** | Marrom-chocolate | StatPearls NBK537317; PMC2977536 |
| **Carotenemia** | Laranja-amarelado | StatPearls NBK534878; PMC12612610 |

Para cada diagnóstico, o sistema retorna grau de severidade (Leve / Moderado / Grave), cor hex mediana, scores de confiança e mensagem clínica com interferências analíticas e recomendações de conduta.

## Stack

**Backend**
- Python 3.12
- FastAPI + Uvicorn
- OpenCV 4 — captura de câmera e análise HSV
- scikit-learn — RandomForestClassifier com retreino incremental
- SQLAlchemy + SQLite
- ReportLab — geração de laudos PDF
- PyInstaller — empacotamento como .exe

**Frontend**
- Vanilla JS + HTML/CSS (SPA sem framework)
- Servido diretamente pelo FastAPI como arquivos estáticos

**Desktop shell**
- Electron 29
- Spawna o .exe PyInstaller e abre o BrowserWindow na porta 8000

## Como funciona

```
Câmera / imagem
      │
      ▼
 detector.py          detecta o tubo por contornos (OpenCV)
      │               extrai zona de plasma (região superior do tubo)
      ▼
 classifier.py        converte ROI para HSV
      │               scoring por condição (rule-based)
      │               fallback -> RandomForest se modelo disponível
      ▼
 trainer.py           retreina automaticamente a cada N amostras confirmadas
      │               salvo em ~/LabVision/model.pkl
      ▼
 FastAPI /api/*       serve resultado + histórico + PDF
      │
      ▼
  SPA (browser)       exibe diagnóstico, cor hex, grau, mensagem clínica
```

## Estrutura do projeto

```
labvision/
├── main.py                  # FastAPI app e rotas
├── analyzer/
│   ├── classifier.py        # Scoring HSV + integração ML
│   ├── detector.py          # Detecção do tubo e extração da ROI
│   ├── trainer.py           # RandomForest + retreino incremental
│   ├── quality.py           # Avaliação de qualidade da imagem
│   └── calibrator.py        # Ajuste de ranges HSV por laboratório
├── database/
│   ├── models.py            # Modelos SQLAlchemy (Paciente, Analise, AmostraTreinamento)
│   └── db.py                # Engine SQLite em ~/LabVision/labvision.db
├── reports/
│   └── generator.py         # Geração de laudos PDF e TXT via ReportLab
├── static/                  # SPA (HTML, CSS, JS)
├── electron/
│   └── main.js              # Shell Electron
├── requirements.txt
└── package.json
```

## API

| Método | Rota | Descrição |
|---|---|---|
| POST | `/api/analyze` | Analisa imagem enviada (multipart) |
| GET | `/api/quality` | Avalia qualidade do frame da câmera |
| POST | `/api/capture` | Captura e analisa frame atual |
| GET | `/api/calibration` | Retorna ranges HSV configurados |
| POST | `/api/calibration` | Salva ajuste de calibração |
| GET | `/api/history` | Histórico de análises |
| GET | `/api/report/{id}` | Gera e baixa laudo PDF |
| GET/POST | `/api/patients` | Lista e cadastra pacientes |
| POST | `/api/feedback` | Confirma ou corrige diagnóstico |
| POST | `/api/train` | Dispara retreino manual do modelo |

## Instalação para desenvolvimento

**Pré-requisitos:** Python 3.12, Node.js 18+

```bash
# Clone o repositório
git clone https://github.com/Leandrohenri-code/labvision.git
cd labvision

# Backend Python
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# Inicie o servidor
python main.py

# Em outro terminal — shell Electron
npm install
npm start
```

O banco de dados SQLite é criado automaticamente em `~/LabVision/labvision.db` na primeira execução.

## Build para distribuição

```bash
# Gera o .exe com PyInstaller
pyinstaller labvision.spec

# Empacota instalador Windows com Electron Builder
npm run dist
```

O instalador final inclui o backend Python compilado, o Electron e a SPA. O usuário final não precisa de Python ou Node instalados.

## Aprendizado incremental

O sistema começa operando por regras HSV calibradas contra literatura clínica. Conforme o operador confirma ou corrige diagnósticos pela interface, as amostras são salvas no banco local. A cada 5 novas confirmações, o RandomForest é retreinado automaticamente. A partir de 10 amostras por classe, o modelo ML passa a ter prioridade sobre as regras.

O modelo treinado fica em `~/LabVision/model.pkl` e é local por instalação — cada laboratório desenvolve seu próprio modelo calibrado para as condições do ambiente.

## Notas de segurança

A lógica de scoring HSV (pesos Gaussianos por condição clínica, faixas de calibração) e o pipeline de treinamento do RandomForest estão omitidos neste repositório. O sistema está em uso em ambiente laboratorial ativo.

## Autor

Leandro Henri
[github.com/Leandrohenri-code](https://github.com/Leandrohenri-code)
