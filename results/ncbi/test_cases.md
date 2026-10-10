# Cazuri de test – ncbi

Modele comparate: dictionary, crf. Entitățile sunt marcate cu **[[ ]]**, urmate de tip și încredere.

## Cazul 1 – PMID 9831355 (limite greșite)

Erori crf: {'spurious': 1, 'boundary': 1}

**Adnotarea oficială**

I1307K APC and hMLH1 mutations in a non-Jewish family with **[[hereditary non-polyposis colorectal cancer]]**<sub>Disease</sub>. We describe a French Canadian **[[hereditary non-polyposis colorectal cancer]]**<sub>Disease</sub> (**[[HNPCC]]**<sub>Disease</sub>) kindred which carries a novel truncating mutation in hMLH1. Interestingly, the I1307K APC polymorphism, associated with an increased risk of **[[colorectal cancer]]**<sub>Disease</sub>, is also present in this family. The I1307K polymorphism has previously only been identified in individuals of self-reported Ashkenazi Jewish origins. In addition, in this family, there appears to be no relationship between the I1307K polymorphism and the presence or absence of **[[cancer]]**<sub>Disease</sub>.. 

**dictionary**

I1307K **[[APC]]**<sub>Disease 1.00</sub> and hMLH1 mutations in a non-Jewish family with hereditary non-polyposis **[[colorectal cancer]]**<sub>Disease 1.00</sub>. We describe a French Canadian hereditary non-polyposis **[[colorectal cancer]]**<sub>Disease 1.00</sub> (**[[HNPCC]]**<sub>Disease 1.00</sub>) kindred which carries a novel truncating mutation in hMLH1. Interestingly, the I1307K **[[APC]]**<sub>Disease 1.00</sub> polymorphism, associated with an increased risk of **[[colorectal cancer]]**<sub>Disease 1.00</sub>, is also present in this family. The I1307K polymorphism has previously only been identified in individuals of self-reported Ashkenazi Jewish origins. In addition, in this family, there appears to be no relationship between the I1307K polymorphism and the presence or absence of cancer.. 

**crf**

I1307K **[[APC]]**<sub>Disease 0.56</sub> and hMLH1 mutations in a non-Jewish family with **[[hereditary non-polyposis colorectal cancer]]**<sub>Disease 0.98</sub>. We describe a French Canadian **[[hereditary non-polyposis colorectal cancer]]**<sub>Disease 0.90</sub> (**[[HNPCC]]**<sub>Disease 0.96</sub>) kindred which carries a novel truncating mutation in hMLH1. Interestingly, the I1307K APC polymorphism, associated with an increased risk of **[[colorectal cancer]]**<sub>Disease 1.00</sub>, is also present in this family. The I1307K polymorphism has previously only been identified in individuals of self-reported Ashkenazi Jewish origins. In addition, in this family, there appears to be no relationship between the I1307K polymorphism and the presence or **[[absence of cancer]]**<sub>Disease 0.93</sub>.. 

---
## Cazul 2 – PMID 9927033 (marcaj fals)

Erori crf: {'spurious': 2, 'boundary': 1, 'missed': 4}

**Adnotarea oficială**

Human MLH1 deficiency predisposes to **[[hematological malignancy]]**<sub>Disease</sub> and **[[neurofibromatosis type 1]]**<sub>Disease</sub>. Heterozygous germ-line mutations in the DNA mismatch repair genes lead to **[[hereditary nonpolyposis colorectal cancer]]**<sub>Disease</sub>. The disease susceptibility of individuals who constitutionally lack both wild-type alleles is unknown. We have identified three offspring in a **[[hereditary nonpolyposis colorectal cancer]]**<sub>Disease</sub> family who developed **[[hematological malignancy]]**<sub>Disease</sub> at a very early age, and at least two of them displayed signs of **[[neurofibromatosis type 1]]**<sub>Disease</sub> (**[[NF1]]**<sub>Disease</sub>). DNA sequence analysis and allele-specific amplification in two siblings revealed a homozygous MLH1 mutation (C676T-- > Arg226Stop). Thus, a homozygous germ-line MLH1 mutation and consequent mismatch repair deficiency results in a mutator phenotype characterized by **[[leukemia]]**<sub>Disease</sub> and/or **[[lymphoma]]**<sub>Disease</sub> associated with **[[neurofibromatosis type 1]]**<sub>Disease</sub>.. 

**dictionary**

Human MLH1 deficiency predisposes to hematological malignancy and neurofibromatosis type 1. Heterozygous germ-line mutations in the DNA mismatch repair genes lead to **[[hereditary nonpolyposis colorectal cancer]]**<sub>Disease 1.00</sub>. The disease susceptibility of individuals who constitutionally lack both wild-type alleles is unknown. We have identified three offspring in a **[[hereditary nonpolyposis colorectal cancer]]**<sub>Disease 1.00</sub> family who developed hematological malignancy at a very early age, and at least two of them displayed signs of neurofibromatosis type 1 (NF1). DNA sequence analysis and allele-specific amplification in two siblings revealed a homozygous MLH1 mutation (C676T-- > Arg226Stop). Thus, a homozygous germ-line MLH1 mutation and consequent mismatch repair deficiency results in a mutator phenotype characterized by **[[leukemia]]**<sub>Disease 1.00</sub> and/or lymphoma associated with neurofibromatosis type 1.. 

**crf**

Human **[[MLH1 deficiency]]**<sub>Disease 0.89</sub> predisposes to **[[hematological malignancy]]**<sub>Disease 0.95</sub> and neurofibromatosis type 1. Heterozygous germ-line mutations in the DNA mismatch repair genes lead to **[[hereditary nonpolyposis colorectal cancer]]**<sub>Disease 1.00</sub>. The disease susceptibility of individuals who constitutionally lack both wild-type alleles is unknown. We have identified three offspring in a **[[hereditary nonpolyposis colorectal cancer]]**<sub>Disease 0.99</sub> family who developed **[[hematological malignancy]]**<sub>Disease 1.00</sub> at a very early age, and at least two of them displayed signs of neurofibromatosis type 1 (NF1). DNA sequence analysis and allele-specific amplification in two siblings revealed a homozygous MLH1 mutation (C676T-- > Arg226Stop). Thus, a homozygous germ-line MLH1 mutation and consequent mismatch **[[repair deficiency]]**<sub>Disease 0.98</sub> results in a mutator phenotype characterized by **[[leukemia]]**<sub>Disease 1.00</sub> and/or lymphoma associated with **[[neurofibromatosis]]**<sub>Disease 0.62</sub> type 1.. 

---
## Cazul 3 – PMID 9450866 (entitate ratată)

Erori crf: {'missed': 3}

**Adnotarea oficială**

**[[Piebaldism]]**<sub>Disease</sub> with **[[deafness]]**<sub>Disease</sub>: molecular evidence for an expanded syndrome. In a South African girl of Xhosa stock with severe **[[piebaldism]]**<sub>Disease</sub> and profound congenital **[[sensorineural deafness]]**<sub>Disease</sub> we identified a novel missense substitution at a highly conserved residue in the intracellular kinase domain of the KIT proto-oncogene, R796G. Though **[[auditory anomalies]]**<sub>Disease</sub> have been observed in mice with dominant white spotting (W) due to KIT mutations, **[[deafness]]**<sub>Disease</sub> is not typical in human **[[piebaldism]]**<sub>Disease</sub>. Thus, the occurrence of **[[sensorineural deafness]]**<sub>Disease</sub> in this patient extends considerably the phenotypic range of **[[piebaldism]]**<sub>Disease</sub> due to KIT gene mutation in humans and tightens the clinical similarity between **[[piebaldism]]**<sub>Disease</sub> and the various forms of **[[Waardenburg syndrome]]**<sub>Disease</sub>.. 

**dictionary**

**[[Piebaldism]]**<sub>Disease 1.00</sub> with deafness: molecular evidence for an expanded syndrome. In a South African girl of Xhosa stock with severe **[[piebaldism]]**<sub>Disease 1.00</sub> and profound congenital **[[sensorineural deafness]]**<sub>Disease 1.00</sub> we identified a novel missense substitution at a highly conserved residue in the intracellular kinase domain of the KIT proto-oncogene, R796G. Though auditory anomalies have been observed in mice with dominant white spotting (W) due to KIT mutations, deafness is not typical in human **[[piebaldism]]**<sub>Disease 1.00</sub>. Thus, the occurrence of **[[sensorineural deafness]]**<sub>Disease 1.00</sub> in this patient extends considerably the phenotypic range of **[[piebaldism]]**<sub>Disease 1.00</sub> due to KIT gene mutation in humans and tightens the clinical similarity between **[[piebaldism]]**<sub>Disease 1.00</sub> and the various forms of Waardenburg syndrome.. 

**crf**

**[[Piebaldism]]**<sub>Disease 0.85</sub> with deafness: molecular evidence for an expanded syndrome. In a South African girl of Xhosa stock with severe **[[piebaldism]]**<sub>Disease 1.00</sub> and profound congenital **[[sensorineural deafness]]**<sub>Disease 0.82</sub> we identified a novel missense substitution at a highly conserved residue in the intracellular kinase domain of the KIT proto-oncogene, R796G. Though auditory anomalies have been observed in mice with dominant white spotting (W) due to KIT mutations, deafness is not typical in human **[[piebaldism]]**<sub>Disease 0.98</sub>. Thus, the occurrence of **[[sensorineural deafness]]**<sub>Disease 0.94</sub> in this patient extends considerably the phenotypic range of **[[piebaldism]]**<sub>Disease 0.97</sub> due to KIT gene mutation in humans and tightens the clinical similarity between **[[piebaldism]]**<sub>Disease 0.87</sub> and the various forms of **[[Waardenburg syndrome]]**<sub>Disease 0.99</sub>.. 

---
## Cazul 4 – PMID 9856499 (fără erori (caz ușor))

Erori crf: niciuna

**Adnotarea oficială**

**[[Complement C7 deficiency]]**<sub>Disease</sub>: seven further molecular defects and their associated marker haplotypes. Seven further molecular bases of **[[C7 deficiency]]**<sub>Disease</sub> are described. All these new molecular defects involve single-nucleotide events, deletions and substitutions, some of which alter splice sites, and others codons. They are distributed along the C7 gene, but predominantly towards the 3 end. All were found in compound heterozygous individuals. The C6/C7 marker haplotypes associated with most **[[C7 defects]]**<sub>Disease</sub> are tabulated.. 

**dictionary**

**[[Complement C7 deficiency]]**<sub>Disease 1.00</sub>: seven further molecular defects and their associated marker haplotypes. Seven further molecular bases of **[[C7 deficiency]]**<sub>Disease 1.00</sub> are described. All these new molecular defects involve single-nucleotide events, deletions and substitutions, some of which alter splice sites, and others codons. They are distributed along the C7 gene, but predominantly towards the 3 end. All were found in compound heterozygous individuals. The C6/C7 marker haplotypes associated with most C7 defects are tabulated.. 

**crf**

**[[Complement C7 deficiency]]**<sub>Disease 0.90</sub>: seven further molecular defects and their associated marker haplotypes. Seven further molecular bases of **[[C7 deficiency]]**<sub>Disease 1.00</sub> are described. All these new molecular defects involve single-nucleotide events, deletions and substitutions, some of which alter splice sites, and others codons. They are distributed along the C7 gene, but predominantly towards the 3 end. All were found in compound heterozygous individuals. The C6/C7 marker haplotypes associated with most **[[C7 defects]]**<sub>Disease 0.90</sub> are tabulated.. 

---
## Cazul 5 – PMID 9744473 (completare)

Erori crf: niciuna

**Adnotarea oficială**

The R496H mutation of arylsulfatase A does not cause **[[metachromatic leukodystrophy]]**<sub>Disease</sub>. **[[Deficiency of arylsulfatase A]]**<sub>Disease</sub> (ARSA) enzyme activity causes **[[metachromatic leukodystrophy]]**<sub>Disease</sub> (**[[MLD]]**<sub>Disease</sub>). A number of ARSA gene mutations responsible for **[[MLD]]**<sub>Disease</sub> have been identified. Recently, the R496H mutation of ARSA was proposed to be a cause of **[[MLD]]**<sub>Disease</sub> (Draghia et al., 1997). We have investigated the R496H mutation and found this mutation at a relatively high frequency in an African American population (f = 0. 09, n = 61 subjects). The ARSA enzyme activity in subjects with and without the R496H mutation was determined and found to be normal. It is therefore concluded that the R496H mutation of ARSA does not negatively influence the activity of ARSA and is not a cause of **[[MLD]]**<sub>Disease</sub> 

**dictionary**

The R496H mutation of arylsulfatase A does not cause **[[metachromatic leukodystrophy]]**<sub>Disease 1.00</sub>. **[[Deficiency of arylsulfatase A]]**<sub>Disease 1.00</sub> (ARSA) enzyme activity causes **[[metachromatic leukodystrophy]]**<sub>Disease 1.00</sub> (**[[MLD]]**<sub>Disease 1.00</sub>). A number of ARSA gene mutations responsible for **[[MLD]]**<sub>Disease 1.00</sub> have been identified. Recently, the R496H mutation of ARSA was proposed to be a cause of **[[MLD]]**<sub>Disease 1.00</sub> (Draghia et al., 1997). We have investigated the R496H mutation and found this mutation at a relatively high frequency in an African American population (f = 0. 09, n = 61 subjects). The ARSA enzyme activity in subjects with and without the R496H mutation was determined and found to be normal. It is therefore concluded that the R496H mutation of ARSA does not negatively influence the activity of ARSA and is not a cause of **[[MLD]]**<sub>Disease 1.00</sub> 

**crf**

The R496H mutation of arylsulfatase A does not cause **[[metachromatic leukodystrophy]]**<sub>Disease 0.99</sub>. **[[Deficiency of arylsulfatase A]]**<sub>Disease 0.97</sub> (ARSA) enzyme activity causes **[[metachromatic leukodystrophy]]**<sub>Disease 1.00</sub> (**[[MLD]]**<sub>Disease 0.99</sub>). A number of ARSA gene mutations responsible for **[[MLD]]**<sub>Disease 0.98</sub> have been identified. Recently, the R496H mutation of ARSA was proposed to be a cause of **[[MLD]]**<sub>Disease 0.94</sub> (Draghia et al., 1997). We have investigated the R496H mutation and found this mutation at a relatively high frequency in an African American population (f = 0. 09, n = 61 subjects). The ARSA enzyme activity in subjects with and without the R496H mutation was determined and found to be normal. It is therefore concluded that the R496H mutation of ARSA does not negatively influence the activity of ARSA and is not a cause of **[[MLD]]**<sub>Disease 0.99</sub> 

---