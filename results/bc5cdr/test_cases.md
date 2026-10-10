# Cazuri de test – bc5cdr

Modele comparate: dictionary, crf. Entitățile sunt marcate cu **[[ ]]**, urmate de tip și încredere.

## Cazul 1 – PMID 6884395 (limite greșite)

Erori crf: {'boundary': 2, 'spurious': 1, 'missed': 1}

**Adnotarea oficială**

Nontraumatic **[[dissecting aneurysm]]**<sub>Disease</sub> of the basilar artery. A case of nontraumatic **[[dissecting aneurysm]]**<sub>Disease</sub> of the basilar artery in association with **[[hypertension]]**<sub>Disease</sub>, smoke, and **[[oral contraceptives]]**<sub>Chemical</sub> is reported in a young female patient with a **[[locked-in syndrome]]**<sub>Disease</sub>.

**dictionary**

Nontraumatic dissecting **[[aneurysm]]**<sub>Disease 1.00</sub> of the basilar artery. A case of nontraumatic dissecting **[[aneurysm]]**<sub>Disease 1.00</sub> of the basilar artery in association with **[[hypertension]]**<sub>Disease 1.00</sub>, smoke, and **[[oral contraceptives]]**<sub>Chemical 1.00</sub> is reported in a young female patient with a locked-in syndrome.

**crf**

Nontraumatic dissecting **[[aneurysm]]**<sub>Disease 0.70</sub> of the basilar artery. A case of nontraumatic dissecting **[[aneurysm]]**<sub>Disease 0.77</sub> of the basilar artery in association with **[[hypertension]]**<sub>Disease 0.99</sub>, **[[smoke]]**<sub>Disease 0.46</sub>, and **[[oral contraceptives]]**<sub>Chemical 0.96</sub> is reported in a young female patient with a locked-in syndrome.

---
## Cazul 2 – PMID 1280054 (marcaj fals)

Erori crf: {'spurious': 1, 'missed': 1}

**Adnotarea oficială**

Fatal **[[myeloencephalopathy]]**<sub>Disease</sub> due to intrathecal **[[vincristine]]**<sub>Chemical</sub> administration. **[[Vincristine]]**<sub>Chemical</sub> was accidentally given intrathecally to a child with **[[leukaemia]]**<sub>Disease</sub>, producing **[[sensory and motor dysfunction]]**<sub>Disease</sub> followed by **[[encephalopathy]]**<sub>Disease</sub> and death. Separate times for administering **[[vincristine]]**<sub>Chemical</sub> and intrathecal therapy is recommended.

**dictionary**

Fatal **[[myeloencephalopathy]]**<sub>Disease 1.00</sub> due to intrathecal **[[vincristine]]**<sub>Chemical 1.00</sub> administration. **[[Vincristine]]**<sub>Chemical 1.00</sub> was accidentally given intrathecally to a child with **[[leukaemia]]**<sub>Disease 1.00</sub>, producing sensory and motor dysfunction followed by **[[encephalopathy]]**<sub>Disease 1.00</sub> and **[[death]]**<sub>Disease 1.00</sub>. Separate times for administering **[[vincristine]]**<sub>Chemical 1.00</sub> and intrathecal therapy is recommended.

**crf**

Fatal **[[myeloencephalopathy]]**<sub>Disease 0.99</sub> due to intrathecal **[[vincristine]]**<sub>Chemical 0.98</sub> administration. **[[Vincristine]]**<sub>Chemical 0.99</sub> was accidentally given intrathecally to a child with **[[leukaemia]]**<sub>Disease 1.00</sub>, producing sensory and motor dysfunction followed by **[[encephalopathy]]**<sub>Disease 1.00</sub> and **[[death]]**<sub>Disease 0.99</sub>. Separate times for administering **[[vincristine]]**<sub>Chemical 0.99</sub> and intrathecal therapy is recommended.

---
## Cazul 3 – PMID 15953230 (entitate ratată)

Erori crf: {'missed': 1}

**Adnotarea oficială**

Two cases of **[[amisulpride]]**<sub>Chemical</sub> **[[overdose]]**<sub>Disease</sub>: a cause for **[[prolonged QT syndrome]]**<sub>Disease</sub>. Two cases of deliberate self-**[[poisoning]]**<sub>Disease</sub> with 5 g and 3.6 g of **[[amisulpride]]**<sub>Chemical</sub>, respectively, are reported. In both cases, **[[QT prolongation]]**<sub>Disease</sub> and **[[hypocalcaemia]]**<sub>Disease</sub> were noted. The **[[QT prolongation]]**<sub>Disease</sub> appeared to respond to administration of i.v. **[[calcium gluconate]]**<sub>Chemical</sub>.

**dictionary**

Two cases of **[[amisulpride]]**<sub>Chemical 1.00</sub> **[[overdose]]**<sub>Disease 1.00</sub>: a cause for prolonged QT syndrome. Two cases of deliberate self-**[[poisoning]]**<sub>Disease 1.00</sub> with 5 g and 3.6 g of **[[amisulpride]]**<sub>Chemical 1.00</sub>, respectively, are reported. In both cases, **[[QT prolongation]]**<sub>Disease 1.00</sub> and hypocalcaemia were noted. The **[[QT prolongation]]**<sub>Disease 1.00</sub> appeared to respond to administration of i.v. **[[calcium gluconate]]**<sub>Chemical 1.00</sub>.

**crf**

Two cases of **[[amisulpride]]**<sub>Chemical 0.98</sub> **[[overdose]]**<sub>Disease 0.94</sub>: a cause for **[[prolonged QT syndrome]]**<sub>Disease 0.90</sub>. Two cases of deliberate self-poisoning with 5 g and 3.6 g of **[[amisulpride]]**<sub>Chemical 1.00</sub>, respectively, are reported. In both cases, **[[QT prolongation]]**<sub>Disease 0.93</sub> and **[[hypocalcaemia]]**<sub>Disease 0.99</sub> were noted. The **[[QT prolongation]]**<sub>Disease 0.82</sub> appeared to respond to administration of i.v. **[[calcium gluconate]]**<sub>Chemical 0.99</sub>.

---
## Cazul 4 – PMID 16323982 (tip greșit)

Erori crf: {'type': 1, 'boundary': 2, 'missed': 3}

**Adnotarea oficială**

Antiandrogenic therapy can cause **[[coronary arterial disease]]**<sub>Disease</sub>. AIM: To study the change of lipid metabolism by antiandrogen therapy in patients with **[[prostate cancer]]**<sub>Disease</sub>. MATERIALS AND METHODS: We studied with a 2.5 years follow-up the changes in plasma **[[cholesterols]]**<sub>Chemical</sub> (**[[C]]**<sub>Chemical</sub>), **[[triglycerides]]**<sub>Chemical</sub> (**[[TG]]**<sub>Chemical</sub>), lipoproteins (LP), and apolipoproteins (Apo) B-100, A-I, and A-II pro fi les in 24 patients of mean age 60 years with low risk **[[prostate cancer]]**<sub>Disease</sub> (stage: T1cN0M0, Gleason score: 2-5) during treatment with **[[cyproterone acetate]]**<sub>Chemical</sub> (**[[CPA]]**<sub>Chemical</sub>) without surgical management or radiation therapy. RESULTS: Significant decreases of HDL-C, Apo A-I and Apo A-II and an increase of **[[triglyceride]]**<sub>Chemical</sub> levels in VLDL were induced by **[[CPA]]**<sub>Chemical</sub>. After a period of 2.5 years on **[[CPA]]**<sub>Chemical</sub> treatment, four patients out of twenty-four were found to be affected by **[[coronary heart disease]]**<sub>Disease</sub>. CONCLUSIONS: Ischaemic **[[coronary arteriosclerosis]]**<sub>Disease</sub> with an incidence rate of 16.6% as caused by prolonged **[[CPA]]**<sub>Chemical</sub> therapy is mediated through changes in HDL **[[cholesterol]]**<sub>Chemical</sub>, Apo A-I and Apo A-II pro fi les, other than the well-known **[[hyperglyceridemic effect]]**<sub>Disease</sub> caused by **[[estrogen]]**<sub>Chemical</sub>.

**dictionary**

Antiandrogenic therapy can cause coronary arterial disease. AIM: To study the change of lipid metabolism by antiandrogen therapy in patients with **[[prostate cancer]]**<sub>Disease 1.00</sub>. MATERIALS AND METHODS: We studied with a 2.5 years follow-up the changes in plasma cholesterols (C), **[[triglycerides]]**<sub>Chemical 1.00</sub> (**[[TG]]**<sub>Disease 1.00</sub>), lipoproteins (LP), and apolipoproteins (Apo) B-100, A-I, and A-II pro fi les in 24 patients of mean age 60 years with low risk **[[prostate cancer]]**<sub>Disease 1.00</sub> (stage: T1cN0M0, Gleason score: 2-5) during treatment with **[[cyproterone acetate]]**<sub>Chemical 1.00</sub> (**[[CPA]]**<sub>Chemical 1.00</sub>) without surgical management or radiation therapy. RESULTS: Significant decreases of HDL-C, Apo A-I and Apo A-II and an increase of triglyceride levels in VLDL were induced by **[[CPA]]**<sub>Chemical 1.00</sub>. After a period of 2.5 years on **[[CPA]]**<sub>Chemical 1.00</sub> treatment, four patients out of twenty-four were found to be affected by **[[coronary heart disease]]**<sub>Disease 1.00</sub>. CONCLUSIONS: Ischaemic coronary arteriosclerosis with an incidence rate of 16.6% as caused by prolonged **[[CPA]]**<sub>Chemical 1.00</sub> therapy is mediated through changes in HDL **[[cholesterol]]**<sub>Chemical 1.00</sub>, Apo A-I and Apo A-II pro fi les, other than the well-known hyperglyceridemic effect caused by **[[estrogen]]**<sub>Chemical 1.00</sub>.

**crf**

Antiandrogenic therapy can cause coronary arterial disease. AIM: To study the change of lipid metabolism by antiandrogen therapy in patients with **[[prostate cancer]]**<sub>Disease 1.00</sub>. MATERIALS AND METHODS: We studied with a 2.5 years follow-up the changes in plasma cholesterols (C), **[[triglycerides]]**<sub>Chemical 0.96</sub> (**[[TG]]**<sub>Disease 0.58</sub>), lipoproteins (LP), and apolipoproteins (Apo) B-100, A-I, and A-II pro fi les in 24 patients of mean age 60 years with low risk **[[prostate cancer]]**<sub>Disease 0.78</sub> (stage: T1cN0M0, Gleason score: 2-5) during treatment with **[[cyproterone acetate]]**<sub>Chemical 1.00</sub> (**[[CPA]]**<sub>Chemical 1.00</sub>) without surgical management or radiation therapy. RESULTS: Significant decreases of HDL-C, Apo A-I and Apo A-II and an increase of **[[triglyceride]]**<sub>Chemical 0.99</sub> levels in VLDL were induced by **[[CPA]]**<sub>Chemical 1.00</sub>. After a period of 2.5 years on **[[CPA]]**<sub>Chemical 0.96</sub> treatment, four patients out of twenty-four were found to be affected by **[[coronary heart disease]]**<sub>Disease 0.99</sub>. CONCLUSIONS: **[[Ischaemic coronary arteriosclerosis]]**<sub>Disease 0.93</sub> with an incidence rate of 16.6% as caused by prolonged **[[CPA]]**<sub>Chemical 0.99</sub> therapy is mediated through changes in HDL **[[cholesterol]]**<sub>Chemical 0.97</sub>, Apo A-I and Apo A-II pro fi les, other than the well-known **[[hyperglyceridemic]]**<sub>Disease 1.00</sub> effect caused by **[[estrogen]]**<sub>Chemical 0.99</sub>.

---
## Cazul 5 – PMID 6453500 (fără erori (caz ușor))

Erori crf: niciuna

**Adnotarea oficială**

**[[Toxic hepatitis]]**<sub>Disease</sub> induced by **[[disulfiram]]**<sub>Chemical</sub> in a non-alcoholic. A reversible **[[toxic liver damage]]**<sub>Disease</sub> was observed in a non-alcoholic woman treated with **[[disulfiram]]**<sub>Chemical</sub>. The causative relationship was proven by challenge.

**dictionary**

**[[Toxic hepatitis]]**<sub>Disease 1.00</sub> induced by **[[disulfiram]]**<sub>Chemical 1.00</sub> in a non-alcoholic. A reversible toxic **[[liver damage]]**<sub>Disease 1.00</sub> was observed in a non-alcoholic woman treated with **[[disulfiram]]**<sub>Chemical 1.00</sub>. The causative relationship was proven by challenge.

**crf**

**[[Toxic hepatitis]]**<sub>Disease 0.59</sub> induced by **[[disulfiram]]**<sub>Chemical 1.00</sub> in a non-alcoholic. A reversible **[[toxic liver damage]]**<sub>Disease 0.94</sub> was observed in a non-alcoholic woman treated with **[[disulfiram]]**<sub>Chemical 0.98</sub>. The causative relationship was proven by challenge.

---