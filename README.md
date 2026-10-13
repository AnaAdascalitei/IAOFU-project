# Second Reader

**Adnotare biomedicală asistată de AI, cu decizia finală la om.**
Proiect IAOFU (Inteligență artificială orientată către factorul uman), Master Știința Datelor, 2026–2027.

AI-ul „scrie cu creionul”: marchează bolile și substanțele chimice din abstracte
științifice și arată cât de sigur este. Omul „confirmă cu pixul”: acceptă,
respinge sau corectează fiecare marcaj.

## Legătura cu tema 6 din lista cursului

Proiectul este tema 6 („Instrument de adnotare centrată pe om pentru analiză
literară”) aplicată pe texte științifice:

| Tema 6 | Second Reader |
|---|---|
| IA sugerează teme, metafore, emoții | IA sugerează boli și substanțe chimice, cu nivel de încredere |
| Utilizatorii acceptă / resping / editează sugestiile | Butoanele ✓ / ✗ / Editează, plus Adaugă și ↶ Anulează |
| Sistemul învață din corecțiile utilizatorului | Termenii confirmați sunt propuși automat mai departe; cei respinși nu mai sunt propuși; corecturile pot fi adăugate la reantrenare |
| Hărți semantice vizualizează conținutul textului | Tab-ul „Hartă semantică”: substanțe legate de boli din aceeași propoziție |
| Măsoară încărcătura cognitivă, încrederea și utilitatea | Tab-ul „Chestionar”: NASA-TLX, încredere, utilitate + timpul și acțiunile înregistrate |
| Eseu: Schimbă AI modul în care citim? | Eseul final |

## Instalare

```bash
pip install -r requirements.txt
```

Python 3.10+. Corpusurile se descarcă automat la prima rulare, în `data/`.

## Interfața

```bash
python scripts/train_model.py   # o singură dată, ≈ 1 minut (altfel se antrenează la prima pornire)
streamlit run app.py
```

Se deschide în browser. Fiecare participant introduce un ID fără nume (de ex. `P01`).

![Interfața de adnotare](docs/interfata_adnotare.png)

- **Adnotare**: abstractul cu propunerile colorate (roșu = boală, albastru =
  substanță). Contur = nedecis, fundal = confirmat, tăiat = respins. Când
  încrederea e afișată, propunerile sub 0,8 au contur punctat. „Gata” devine
  activ doar după ce toate propunerile au fost decise.
- **Hartă semantică**: graful substanță – boală construit din abstractele confirmate (vezi `docs/harta_semantica.png`).
- **Chestionar**: NASA-TLX (încărcare cognitivă), încredere și utilitate, pe scală 1–7.
- **Despre**: ce face instrumentul, ce înregistrează și ce limite are.
- **Mod „Text liber”**: lipești orice fragment științific în engleză (pentru demonstrație).
- **Mod „Fișier”**: încarci un articol (.pdf cu text selectabil, .docx, .txt). Textul e
  împărțit în fragmente de ~1.500 de caractere (bibliografia e ignorată), pe care le
  adnotezi pe rând. La final descarci adnotările ca JSON sau CSV.
  - **PDF**: fiecare pagină e un fragment; vezi pagina originală cu propunerile desenate
    peste ea, lângă text. La final poți descărca **PDF-ul adnotat** (evidențieri reale,
    vizibile în orice cititor de PDF).
  - Fișierele se încarcă din bara laterală: **Adaugă fișier** (din calculator) sau
    **Alege din folder** (folderul `articole/` de lângă `app.py`, ignorat de git).
- **Tipuri noi de entități**: în „Tipuri de entități” poți crea tipuri proprii (genă,
  organism, proces…). Modelul recunoaște singur doar bolile și substanțele; tipurile noi le
  învață din exemplele tale: când marchezi un termen, sistemul propune imediat celelalte
  apariții din text și din fragmentele următoare.

Tot ce face participantul se salvează în `results/study/`:
`annotations_<ID>.jsonl` (propuneri, decizii, timpi, jurnalul acțiunilor),
`feedback_<ID>.json` (ce a învățat sistemul), `questionnaire_<ID>.json`.

## Studiul cu utilizatori

- **Material**: 8 abstracte scurte din setul de test BC5CDR (nevăzute de model la antrenare).
- **Condiții**: încrederea AI-ului afișată vs. ascunsă, în cadrul aceluiași participant.
  În modul „Automat”, participanții cu ID par văd încrederea la primele 4 abstracte,
  cei cu ID impar la ultimele 4, ca ordinea să fie contrabalansată.
- **După abstracte**: chestionarul din tab-ul „Chestionar”.
- **Analiză**:

```bash
python scripts/analyze_study.py
```

Compară cele două condiții: timp, F1-ul adnotării finale, **câte propuneri
greșite au fost acceptate** (automation bias) și câte propuneri corecte au fost
respinse. Cu 4–6 participanți, concluziile sunt exploratorii.

## Rulare (evaluarea automată)

```bash
# 1. Antrenează și evaluează modelele (≈ 1 minut pe laptop)
python scripts/run_baselines.py --dataset ncbi
python scripts/run_baselines.py --dataset bc5cdr

# 2. Verifică dacă încrederea modelului are sens (pentru experiment)
python scripts/confidence_analysis.py --dataset bc5cdr

# 3. Generează cele 5 cazuri de test
python scripts/make_test_cases.py --dataset bc5cdr

# Teste
pytest
```

Opțional, modelul preantrenat scispaCy (necesită descărcarea modelului, vezi
`second_reader/models/scispacy_model.py`):

```bash
python scripts/run_baselines.py --dataset bc5cdr --models dictionary crf scispacy
```

## Date

| Corpus | Ce conține | Antrenare | Test | Sursă |
|---|---|---|---|---|
| **NCBI Disease** | boli | 692 abstracte (train + devel) | 100 abstracte, 960 mențiuni | Doğan et al., 2014 |
| **BC5CDR** | boli, substanțe chimice, relații | 1.000 abstracte (train + devel) | 500 abstracte, 9.809 mențiuni | Li et al., 2016 |

Ambele sunt corpusuri publice pentru cercetare, adnotate manual de experți, cu
seturi de test separate. Setul de test nu este folosit niciodată la antrenare.
Nu folosim date de pacienți. **De verificat și trecut în raport: licența exactă a fiecărui corpus.**

## Modele

| Model | Ce este | Rol în proiect |
|---|---|---|
| `dictionary` | Potrivire după cea mai lungă expresie din dicționarul construit pe datele de antrenare | Varianta simplă de comparație (baseline) |
| `crf` | Conditional Random Field pe etichete BIO, cu trăsături de cuvânt și context | Modelul principal; dă și **nivelul de încredere** pentru fiecare entitate |
| `scispacy` (opțional) | Model biomedical preantrenat `en_ner_bc5cdr_md` | Comparație cu un model de specialitate |

## Rezultate (setul de test)

**NCBI Disease**

| Model | Precizie | Recall | F1 strict | F1 lenient |
|---|---|---|---|---|
| dictionary | 0,839 | 0,577 | 0,684 | 0,765 |
| crf | 0,829 | 0,732 | **0,778** | **0,871** |

**BC5CDR**

| Model | Tip | Precizie | Recall | F1 strict | F1 lenient |
|---|---|---|---|---|---|
| dictionary | toate | 0,907 | 0,677 | 0,775 | 0,825 |
| crf | toate | 0,872 | 0,790 | **0,829** | **0,895** |
| crf | Chemical | 0,923 | 0,818 | 0,868 | 0,898 |
| crf | Disease | 0,812 | 0,756 | 0,783 | 0,892 |

- **Strict**: entitatea trebuie găsită cu exact aceleași limite. **Lenient**: e suficientă suprapunerea.
- Dicționarul e precis, dar ratează multe entități. CRF-ul găsește mult mai multe, cu o precizie puțin mai mică.
- Diferența mare dintre strict și lenient arată că multe erori sunt de **limite**
  („aneurysm” în loc de „dissecting aneurysm”), exact tipul de eroare pe care
  omul îl poate corecta ușor în interfață.

### Încrederea modelului e informativă

Precizia CRF pe BC5CDR, în funcție de încrederea afișată:

| Încredere | Predicții | Precizie |
|---|---|---|
| < 0,50 | 96 | 0,39 |
| 0,50–0,70 | 701 | 0,56 |
| 0,70–0,80 | 498 | 0,62 |
| 0,80–0,90 | 734 | 0,71 |
| 0,90–0,95 | 702 | 0,81 |
| ≥ 0,95 | 6.157 | 0,96 |

Sugestiile cu încredere mică sunt greșite mult mai des. Asta justifică
experimentul principal: **îi ajută pe oameni să vadă încrederea, ca să fie
atenți exact la sugestiile nesigure?**

## Analiza erorilor

`results/<corpus>/errors_<model>.csv` conține fiecare eroare cu una din categoriile:

| Categorie | Exemplu real (NCBI, CRF) |
|---|---|
| `boundary` – limite greșite | „hyperphenylalaninemia” în loc de „mild hyperphenylalaninemia” |
| `spurious` – marcaj fals | „APC” marcat ca boală, deși în propoziție e gena APC |
| `missed` – entitate ratată | abrevierea „CT” pentru „copper toxicosis” |
| `type` – tip greșit | o substanță marcată ca boală |

## Cost, corectare și limite (cerințe comune ale cursului)

- **Costul apelurilor**: zero. Modelul rulează local, fără API extern; textul nu
  părăsește calculatorul.
- **Corectare și anulare**: orice propunere poate fi acceptată, respinsă sau
  editată; orice acțiune se anulează cu ↶; nimic nu se salvează înainte de „Gata”.
- **Limite**: modelul a învățat din abstracte biomedicale în engleză; harta
  semantică arată apariții în aceeași propoziție, nu relații cauzale
  confirmate; învățarea din corecturi e per participant.

## Structura

```
app.py                 interfața (Streamlit)
second_reader/
  data.py              descărcare + citire format PubTator
  text.py              tokenizare, propoziții, conversie entități <-> BIO
  evaluate.py          scoruri strict / lenient + categorii de erori
  feedback.py          învățarea din corecturile utilizatorului
  models/
    dictionary.py      baseline
    crf.py             model principal, cu încredere
    scispacy_model.py  model preantrenat (opțional)
scripts/
  train_model.py       antrenează modelul pentru interfață (opțional cu corecturi)
  run_baselines.py     antrenare + evaluare + salvare rezultate
  confidence_analysis.py
  make_test_cases.py   cele 5 cazuri de test
  analyze_study.py     analiza studiului cu utilizatori
tests/                 teste rapide (pytest)
data/                  corpusurile (descărcate automat, nu se urcă pe git)
models/                modelul antrenat (generat local, nu se urcă pe git)
results/               metrici, erori, predicții, cazuri de test, studiu
```