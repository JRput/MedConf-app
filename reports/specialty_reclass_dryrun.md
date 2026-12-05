# Specialty reclassification dry run (REPORT ONLY, nothing written)

- Live rows read: 1911
- Total rows that would change: 762
- Sources affected: 110

> Reading this report: stored specialties mostly come from the LLM (it wins over the classifier at scrape time), so the totals below are mostly LLM-vs-classifier disagreement that already existed. Re-running the OLD classifier over the same rows against the NEW one differs on only 32 of 1911 rows (29 Resus, 5 RCGP CPR/BLS, 3 ICM/critical-care, 1 radiology fixed), so the title-first change itself loses nothing measurable. Nothing was written to the database.

## Top 10 sources by changes

- source 1: 81
- source 28: 38
- source 4: 33
- source 25: 33
- source 27: 33
- source 59: 29
- source 3: 22
- source 26: 20
- source 12: 19
- source 60: 16

## Per source

### Source 1: 81 changes
- General Practice -> GP Training: 11
- General Practice -> Leadership & Management: 11
- General Practice -> Emergency Medicine: 10
- General Practice -> Faculty & Networking: 9
- Minor Surgery -> Minor Surgery & Procedures: 8
- General Practice -> Wellbeing: 7
- Minor Surgery -> Musculoskeletal & Trauma: 6
- General Practice -> Finance & Pensions: 4
- General Practice -> Paediatrics: 3
- General Practice -> Mental Health: 2
- General Practice -> Men's Health: 2
- Exam Preparation -> Finance & Pensions: 1
- General Practice -> Dermatology: 1
- General Practice -> Geriatric Medicine: 1
- General Practice -> Cardiology: 1
- General Practice -> Infectious Disease: 1
- General Practice -> Telehealth: 1
- General Practice -> Oncology: 1
- General Practice -> Musculoskeletal & Trauma: 1

  - 206 | Finance session for Mid-career GPs | General Practice -> Finance & Pensions
  - 343 | Minor Surgery Skills | Entry Level (includes DOPS) | Manchester | Minor Surgery -> Minor Surgery & Procedures
  - 347 | Minor Surgery Skills | Entry Level (includes DOPS) | Swindon | Minor Surgery -> Minor Surgery & Procedures
  - 348 | Learn & Connect: 6-8 week baby check, Warrington, 9.00am | General Practice -> Paediatrics
  - 349 | Learn & Connect: 6-8 week baby check, Warrington, 11.30am | General Practice -> GP Training
  - 351 | Minor Surgery Skills | Entry Level (includes DOPS) | Birmingham | Minor Surgery -> Minor Surgery & Procedures
  - 352 | Financial Survival Guide for IMGs in the UK | Exam Preparation -> Finance & Pensions
  - 354 | Wesleyan - I’m a GPST, what should I know about pensions? | General Practice -> Finance & Pensions
  - 469 | Thames Valley Faculty : Managing change, Tricky Conversations and Perfectionism as a Mid-c | General Practice -> Leadership & Management
  - 489 | How to C.A.L.M Your Fears | General Practice -> Wellbeing

### Source 28: 38 changes
- General Surgery -> Surgery (RCS): 5
- Trauma & Orthopaedics -> Musculoskeletal & Trauma: 4
- General Surgery -> GP Training: 3
- General Surgery -> Dentistry: 2
- ENT Surgery -> Diabetes & Endocrinology: 2
- General Surgery -> Leadership & Management: 2
- Orthodontics -> Exam Preparation: 2
- Surgical Course -> Surgery (RCS): 2
- Trauma & Orthopaedics -> Surgery (RCS): 2
- ENT Surgery -> GP Training: 2
- Neurosurgery -> Musculoskeletal & Trauma: 1
- Paediatric Surgery -> Paediatrics: 1
- General Surgery -> Research: 1
- General Dentistry -> Dentistry: 1
- Trauma & Orthopaedics -> Surgery (General): 1
- Special Care Dentistry -> Dentistry: 1
- Surgical -> GP Training: 1
- ENT Surgery -> Surgery (RCS): 1
- Surgical -> Surgery (RCS): 1
- General Surgery -> Surgery (General): 1
- Surgical -> Surgery (General): 1
- Surgery -> Dentistry: 1

  - 1447 | 10th Surgical Approaches to the Spine | Neurosurgery -> Musculoskeletal & Trauma
  - 1450 | Event Details - 25th QI & Audit Symposium 2027 | General Surgery -> Dentistry
  - 1457 | Advanced Trauma Life Support (ATLS) | Trauma & Orthopaedics -> Musculoskeletal & Trauma
  - 1460 | Sorry, we couldn't perform that operation... | Trauma & Orthopaedics -> Musculoskeletal & Trauma
  - 1463 | BAETS Parathyroid Masterclass | ENT Surgery -> Diabetes & Endocrinology
  - 1465 | BAETS Thyroid Masterclass | ENT Surgery -> Diabetes & Endocrinology
  - 1469 | Basic Skills in Paediatric Surgery | Paediatric Surgery -> Paediatrics
  - 1470 | Course Details - Basic Surgical Skills | General Surgery -> Surgery (RCS)
  - 1471 | Basic Surgical Skills (Cardiff) | General Surgery -> Surgery (RCS)
  - 1472 | Sorry, we couldn't perform that operation... | General Surgery -> Research

### Source 4: 33 changes
- Medical Leadership -> Leadership & Management: 13
- Medical Education -> GP Training: 8
- Medical Education -> Faculty & Networking: 5
- Medical Education -> Exam Preparation: 1
- Medical Education -> Cardiology: 1
- Internal Medicine -> Diabetes & Endocrinology: 1
- General Medicine -> Musculoskeletal & Trauma: 1
- Medical Leadership -> Finance & Pensions: 1
- Medical Education -> Leadership & Management: 1
- Medical Leadership -> GP Training: 1

  - 464 | Communication skills for PACES | Medical Education -> Exam Preparation
  - 471 | Educational Supervisor workshop and accreditation | Medical Education -> GP Training
  - 717 | Update in medicine - Southampton 2027 | Medical Education -> Cardiology
  - 824 | Update in medicine - London 2027 | Internal Medicine -> Diabetes & Endocrinology
  - 825 | Update in medicine - Cambridge 2027 | General Medicine -> Musculoskeletal & Trauma
  - 1031 | Update in medicine - Belfast 2027 | Medical Education -> Faculty & Networking
  - 1078 | Update in medicine - Liverpool 2027 | Medical Education -> Faculty & Networking
  - 1079 | Update in medicine - York 2027 | Medical Education -> Faculty & Networking
  - 1080 | Update in medicine - Reading 2027 | Medical Education -> Faculty & Networking
  - 1694 | Aspiring women leaders | Medical Leadership -> Leadership & Management

### Source 25: 33 changes
- Medical Education -> GP Training: 5
- Medical Education -> Surgery (RCS): 4
- Medical Education -> Musculoskeletal & Trauma: 3
- Medical Education -> Exam Preparation: 3
- Medical Education -> Leadership & Management: 2
- Medical Education -> Neurology: 1
- Medical Education -> Oncology: 1
- Otolaryngology -> ENT: 1
- Medical Education -> Paediatrics: 1
- Medical Education -> Aesthetic & Cosmetic Medicine: 1
- Medical Education -> Gastroenterology: 1
- Medical Education -> Cardiology: 1
- Medical Education -> Respiratory: 1
- Medical Education -> Dentistry: 1
- Orthopaedic Surgery -> Exam Preparation: 1
- General Surgery -> Surgery (General): 1
- ENT Surgery -> ENT: 1
- Urology -> Men's Health: 1
- Medical Education -> Geriatric Medicine: 1
- Palliative Care -> Oncology: 1
- Gastroenterology -> Leadership & Management: 1

  - 1346 | MRCS Part B Preparation Course | Medical Education -> Surgery (RCS)
  - 1351 | Training the Clinical Trainer | Medical Education -> GP Training
  - 1354 | Focus on Neurology for PACES Candidates | Medical Education -> Neurology
  - 1367 | Developing the Clinical Trainer: Teaching Skills for Early Stage Trainees | Medical Education -> GP Training
  - 1375 | IMPACT | Medical Education -> GP Training
  - 1384 | Basic Surgical Skills Course | Medical Education -> Surgery (RCS)
  - 1385 | Procedural Skills for Medical Trainees | Medical Education -> GP Training
  - 1397 | Cancer Conference 2025 Recording | Medical Education -> Oncology
  - 1418 | Care of the Critically Ill Surgical Patient (CCrISP) | Medical Education -> Surgery (RCS)
  - 1419 | Head and Neck Dissection Course | Otolaryngology -> ENT

### Source 27: 33 changes
- Psychiatry -> Mental Health: 26
- Child and Adolescent Psychiatry -> Paediatrics: 1
- Neuropsychiatry -> Mental Health: 1
- Forensic Psychiatry -> Mental Health: 1
- Old Age Psychiatry -> Mental Health: 1
- Medical Psychotherapy -> General Practice: 1
- Psychiatry -> Exam Preparation: 1
- Child and Adolescent Psychiatry -> Mental Health: 1

  - 1429 | CAPSS Masterclass #20 Clinical Perspectives: Working with Children and Adolescents with In | Child and Adolescent Psychiatry -> Paediatrics
  - 1430 | Connected care: old age liaison psychiatry across the system | Psychiatry -> Mental Health
  - 1431 | Essentials of neuropsychiatry for psychiatrists: Epilepsy and Parkinson’s Disease | Neuropsychiatry -> Mental Health
  - 1432 | Faculty of Forensic Psychiatry Conference 2027 | Forensic Psychiatry -> Mental Health
  - 1436 | Faculty of Old Age Psychiatry Annual Conference 2027 | Old Age Psychiatry -> Mental Health
  - 1441 | Faculty of Liaison Psychiatry Annual Conference 2027 | Psychiatry -> Mental Health
  - 1752 | Faculty of Medical Psychotherapy Annual Conference 2027 | Medical Psychotherapy -> General Practice
  - 1753 | Faculty of Intellectual Disability Spring Conference 2027 | Psychiatry -> Mental Health
  - 1956 | Volunteering and International Psychiatry SIG Winter Conference 2026 - Global Psychiatry i | Psychiatry -> Mental Health
  - 2149 | RCPsych in Scotland Working Retired Psychiatrists Group Meeting 2027 | Psychiatry -> Mental Health

### Source 59: 29 changes
- Emergency Medicine -> Leadership & Management: 17
- Emergency Medicine -> Medical Education: 4
- Emergency Medicine -> Research: 1
- Emergency Medicine -> Mental Health: 1
- Emergency Medicine -> Exam Preparation: 1
- Emergency Medicine -> Musculoskeletal & Trauma: 1
- Emergency Medicine -> Paediatrics: 1
- Emergency Medicine -> Oncology: 1
- Emergency Medicine -> Faculty & Networking: 1
- Emergency Medicine -> Cardiology: 1

  - 2560 | Emirates Society of Emergency Medicine Conference 2026 (ESEM26) | Emergency Medicine -> Research
  - 2561 | ACEP Accelerate | Emergency Medicine -> Mental Health
  - 2563 | ACEP Leadership & Advocacy Conference | Emergency Medicine -> Leadership & Management
  - 2566 | ACEP Leadership & Advocacy Conference | Emergency Medicine -> Leadership & Management
  - 3053 | Ultrasound Guided Nerve Block | Emergency Medicine -> Medical Education
  - 3054 | Ultrasound Guided Nerve Block | Emergency Medicine -> Medical Education
  - 3080 | Certifying Exam Preparation Course | Emergency Medicine -> Exam Preparation
  - 3530 | Emergency Medicine and Sports Medicine Conference | Emergency Medicine -> Musculoskeletal & Trauma
  - 3658 | 11th International Conference on Pediatric Emergency Medicine | Emergency Medicine -> Paediatrics
  - 3906 | Emergency Procedures One-Day Course 2027 | Emergency Medicine -> Leadership & Management

### Source 3: 22 changes
- Urology -> Oncology: 2
- Public Health -> Primary Care AI / Digital: 2
- Otolaryngology (ENT) -> ENT: 2
- Pathology -> Research: 1
- Cardiology / Transplantation / Endocrinology -> Diabetes & Endocrinology: 1
- Urology -> Leadership & Management: 1
- Radiology -> Dermatology: 1
- Digital Health -> Primary Care AI / Digital: 1
- Otolaryngology (ENT) -> Paediatrics: 1
- Orthopaedics -> Musculoskeletal & Trauma: 1
- Radiology -> Paediatrics: 1
- Palliative Medicine -> Oncology: 1
- Public Health -> Finance & Pensions: 1
- Paediatrics and Child Health -> Diabetes & Endocrinology: 1
- Endocrinology and Diabetes -> Diabetes & Endocrinology: 1
- Public Health -> Medical History & Humanities: 1
- Public Health -> Wellbeing: 1
- Aesthetic Medicine -> Aesthetic & Cosmetic Medicine: 1
- Otolaryngology -> ENT: 1

  - 605 | The human experimental model: Disease biology, discovery and translation | Pathology -> Research
  - 792 | Two revolutions in medicine: The history of open-heart surgery and beta cell therapy | Cardiology / Transplantation / Endocrinology -> Diabetes & Endocrinology
  - 1009 | Andrology update 2026: advances across benign and oncological practice | Urology -> Oncology
  - 1013 | Urothelial cancer: advances, innovation and improving outcomes | Urology -> Oncology
  - 1014 | President's Day 2027: education, leadership and professional fulfilment | Urology -> Leadership & Management
  - 1059 | AI in diagnostic imaging, pathology, and image-dependent specialties | Radiology -> Dermatology
  - 1060 | Digital health and the shift to community care: designing around patients, not technology | Public Health -> Primary Care AI / Digital
  - 1061 | Ethics, liability, and health equity in digital health | Public Health -> Primary Care AI / Digital
  - 1062 | Implementing digital health: evaluation, procurement, and adoption | Digital Health -> Primary Care AI / Digital
  - 1587 | Paediatrics in ENT | Otolaryngology (ENT) -> Paediatrics

### Source 26: 20 changes
- Microbiology -> Oncology: 3
- Medical Examiner -> Exam Preparation: 3
- Haematology -> Leadership & Management: 3
- Microbiology -> Research: 2
- Haematology -> GP Training: 2
- Immunology -> Allergy & Immunology: 1
- Histopathology -> Exam Preparation: 1
- Histopathology -> Medical Education: 1
- Histopathology -> Women's Health: 1
- Histopathology -> Research: 1
- Haematology -> Musculoskeletal & Trauma: 1
- Microbiology -> Infectious Disease: 1

  - 1320 | The British Society for Immunology (BSI) Congress 2026 | Immunology -> Allergy & Immunology
  - 1321 | International Congress of  Antimicrobial Chemotherapy (ICC) | Microbiology -> Oncology
  - 1322 | Autopsy webinar series : Update on the Medical Examiner Service - 2 years on | Histopathology -> Exam Preparation
  - 2591 | British Society for Antimicrobial Chemotherapy (BSAC) Winter Conference: Infection 2026 | Microbiology -> Oncology
  - 2877 | British Society for Antimicrobial Chemotherapy (BSAC) Global Outpatient parenteral antimic | Microbiology -> Oncology
  - 3445 | Medical Examiner Virtual Training | Medical Examiner -> Exam Preparation
  - 3462 | Medical Examiner Virtual Training | Medical Examiner -> Exam Preparation
  - 3464 | Medical Examiners Officer (Virtual training) | Medical Examiner -> Exam Preparation
  - 3666 | Online Teaching and Learning Workshop | Histopathology -> Medical Education
  - 3668 | 12th Advances Against Aspergillosis and Mucormycosis Conference 2027 | Microbiology -> Research

### Source 12: 19 changes
- Radiology -> Exam Preparation: 5
- Radiology -> Medical Education: 4
- Clinical Oncology -> Oncology: 2
- Radiology -> Leadership & Management: 2
- Radiology -> Oncology: 2
- Clinical Oncology -> Women's Health: 1
- Radiology -> Women's Health: 1
- Radiology -> Paediatrics: 1
- Radiology -> Cardiology: 1

  - 968 | The 4th Annual Bristol and RCR Gynaecology Oncology Course 2027 | Clinical Oncology -> Women's Health
  - 1698 | FRCR 2B (Radiology) Exam Preparation Course: Tips & Techniques (January 2027) | Radiology -> Exam Preparation
  - 1699 | FRCR Part 1 (Radiology) Physics Exam Preparation Course (January 2027) | Radiology -> Exam Preparation
  - 1702 | FRCR 2B (Radiology) Exam Preparation Course: Tips & Techniques (March 2027) | Radiology -> Exam Preparation
  - 1704 | FRCR Part 1 (Radiology) Physics Exam Preparation Course (April 2027) | Radiology -> Exam Preparation
  - 1711 | FRCR 2B (Radiology) Exam Preparation Course: Tips & Techniques (September 2027) | Radiology -> Exam Preparation
  - 1934 | Annual Trainee Oncology Meeting (ATOM) 2027 | Clinical Oncology -> Oncology
  - 2140 | AI in healthcare: Implementation, regulation and clinical best practice (May) | Radiology -> Leadership & Management
  - 3454 | RadReach Engagement Day Finding your Confidence, Building your Future (Feb 2027) | Radiology -> Oncology
  - 3513 | The Power of Mentoring: Developing Confident Mentors | Radiology -> Leadership & Management

### Source 60: 16 changes
- Respiratory Medicine -> Respiratory: 12
- Respiratory Medicine -> Cardiology: 2
- Respiratory Medicine -> Paediatrics: 2

  - 2648 | ERS Satellites | Respiratory Medicine -> Respiratory
  - 2650 | Early Detection and Early Action Conference | Respiratory Medicine -> Respiratory
  - 2668 | Virtual school on clinical management of respiratory infections | Respiratory Medicine -> Respiratory
  - 2671 | Putting pieces of the puzzle together: Multimodal personalised sleep apnoea treatment | Respiratory Medicine -> Cardiology
  - 2675 | Identifying a path towards implementation of respiratory oscillometry into research and cl | Respiratory Medicine -> Respiratory
  - 2676 | Respiratory sleep certified training programme – part two | Respiratory Medicine -> Respiratory
  - 3125 | AI-enabled sleep medicine: clinical application in paediatric and adult OSA | Respiratory Medicine -> Paediatrics
  - 3126 | Lower respiratory tract infections in special populations: immunocompromised, chronic dise | Respiratory Medicine -> Respiratory
  - 3444 | Skills course: Advanced image-guided navigation and biopsy of peripheral pulmonary nodules | Respiratory Medicine -> Respiratory
  - 3540 | Foundational course: Paediatric bronchoscopy | Respiratory Medicine -> Paediatrics

### Source 51: 15 changes
- Pathology -> Oncology: 2
- Nuclear Medicine -> Oncology: 2
- Nuclear Medicine -> Cardiology: 2
- Biomedical Research -> Research: 1
- NULL -> Research: 1
- Psychiatry -> Mental Health: 1
- Nuclear Medicine -> Diabetes & Endocrinology: 1
- Nuclear Medicine -> Dentistry: 1
- Nuclear Medicine -> Infectious Disease: 1
- Nuclear Medicine -> Leadership & Management: 1
- Oncology -> Diabetes & Endocrinology: 1
- Urology -> Men's Health: 1

  - 2254 | 6th Caribbean Biomedical Research Days CBRD-2027 | Biomedical Research -> Research
  - 2258 | 17th International Conference on Pathology, Digital Pathology & Cancer | Pathology -> Oncology
  - 2275 | ESMIT Onsite Course “Nuclear Medicine in Breast Cancer” | Nuclear Medicine -> Oncology
  - 2280 | 18th International Conference on Pathology & Laboratory Medicine | Pathology -> Oncology
  - 2284 | ESMIT Live Webinar “Non-oncological PET applications” | Nuclear Medicine -> Oncology
  - 2287 | NMN Symposium: Precision Medicine | NULL -> Research
  - 2303 | NEUROSCIENCE WEEK 2027 | Psychiatry -> Mental Health
  - 2322 | ESMIT Live Webinar “PET in Thyroid Disease” | Nuclear Medicine -> Diabetes & Endocrinology
  - 2326 | ESMIT Live Webinar “Incidental Findings and Limitations of Bone Scan” | Nuclear Medicine -> Dentistry
  - 2333 | ESMIT Live Webinar “Guidelines Meet Reality in Nuclear Cardiology Perfusion Imaging” | Nuclear Medicine -> Cardiology

### Source 52: 14 changes
- Intensive Care Medicine -> Leadership & Management: 3
- Intensive Care Medicine -> Emergency Medicine: 3
- Intensive Care Medicine -> Cardiology: 2
- Intensive Care Medicine -> Research: 2
- Intensive Care Medicine -> Paediatrics: 2
- Intensive Care Medicine -> Public Health: 1
- Intensive Care Medicine -> GP Training: 1

  - 2334 | International Fluid Academy Days (IFAD) 2026 | Intensive Care Medicine -> Leadership & Management
  - 2346 | Global Forum on Cardiology | Intensive Care Medicine -> Cardiology
  - 2350 | "From Trauma to Transformation: Insights on Ending the Epidemic" A Conversation with Selwy | Intensive Care Medicine -> Public Health
  - 2359 | Airway and Mechanical Ventilation Management | Intensive Care Medicine -> Leadership & Management
  - 2367 | Airway and Mechanical Ventilation Management | Intensive Care Medicine -> Leadership & Management
  - 2388 | REVIVE: Mastering the Art and Science of Resuscitation | Intensive Care Medicine -> Emergency Medicine
  - 2414 | 2027 Critical Care Congress | Intensive Care Medicine -> Research
  - 3839 | Is eCPR a viable strategy for OOHCA | Intensive Care Medicine -> Emergency Medicine
  - 3842 | ARDS and ECMO in Trauma | Intensive Care Medicine -> Cardiology
  - 3843 | 7th Annual Surgery Section Trainee Quiz Show | Intensive Care Medicine -> GP Training

### Source 131: 14 changes
- Orthopaedics -> Musculoskeletal & Trauma: 12
- Orthopaedics -> Surgery (RCS): 1
- Paediatric orthopaedics -> Paediatrics: 1

  - 3195 | UKITE 2026 | Orthopaedics -> Surgery (RCS)
  - 3196 | BSCOS Current Concepts 2026 | Paediatric orthopaedics -> Paediatrics
  - 3197 | Advanced Cadaveric Trauma Surgery Course (ACTS) | Orthopaedics -> Musculoskeletal & Trauma
  - 3198 | Core Skills in Orthopaedic Surgery | Orthopaedics -> Musculoskeletal & Trauma
  - 3199 | Ortho Update 2027 | Orthopaedics -> Musculoskeletal & Trauma
  - 3200 | INTENSIVE COURSE IN BASIC SCIENCE IN ORTHOPAEDICS | Orthopaedics -> Musculoskeletal & Trauma
  - 3201 | MSK Ultrasound Injection Skills Workshop: Upper Limb Essentials | Orthopaedics -> Musculoskeletal & Trauma
  - 3202 | Trauma and orthopaedics ST3 interview course | Orthopaedics -> Musculoskeletal & Trauma
  - 3203 | February 2027 - Casting Course 1 | Orthopaedics -> Musculoskeletal & Trauma
  - 3204 | Hand & Wrist Fracture Fixation | Orthopaedics -> Musculoskeletal & Trauma

### Source 50: 13 changes
- Urology -> Men's Health: 6
- Urology -> Oncology: 4
- Urology -> Surgery (General): 2
- Urology -> Leadership & Management: 1

  - 2212 | URO oncology & Robotic urology | Urology -> Oncology
  - 2213 | TOP - Turin Oncology Prostate cancer Masterclass | Urology -> Men's Health
  - 2215 | EAU Talent Incubator Programme - Leadership & Communication | Urology -> Leadership & Management
  - 2217 | Retzius-Sparing Robotic Prostatectomy Masterclass | Urology -> Men's Health
  - 2218 | HUCAD Laparoscopic and Robotic Urology: Kidney & Prostate - Hands-On | 8th Edition | Urology -> Men's Health
  - 2220 | Masterclass on Non-muscle-invasive bladder cancer | Urology -> Oncology
  - 2223 | Masterclass on Muscle-invasive bladder cancer | Urology -> Oncology
  - 2225 | Masterclass on Operative management of benign prostatic obstruction | Urology -> Surgery (General)
  - 3601 | Masterclass on Prostate biopsy | Urology -> Men's Health
  - 3889 | LPCCC – Localised Prostate Cancer Consensus Conference | Urology -> Men's Health

### Source 29: 12 changes
- Paediatrics -> Emergency Medicine: 12

  - 1535 | ALS: 2 Day Course (Advanced Life Support) Course | Paediatrics -> Emergency Medicine
  - 1536 | ALS: Modular (Advanced Life Support) Course | Paediatrics -> Emergency Medicine
  - 1537 | ALS: Recertification (Advanced Life Support) Course | Paediatrics -> Emergency Medicine
  - 1538 | ALS: Recertification Short Course (Advanced Life Support) | Paediatrics -> Emergency Medicine
  - 1539 | e-ALS (Advanced Life Support) Course | Paediatrics -> Emergency Medicine
  - 1540 | e-ILS (Immediate Life Support e-learning) Course | Paediatrics -> Emergency Medicine
  - 1541 | FEEL (Focused Echocardiography in Emergency Life Support) Course | Paediatrics -> Emergency Medicine
  - 1542 | ILS (Immediate Life Support) Course | Paediatrics -> Emergency Medicine
  - 1543 | ILS Recertification (Immediate Life Support) Course | Paediatrics -> Emergency Medicine
  - 1544 | OH-ALS: 2 Day Course (Out-of-Hospital Advanced Life Support) Course | Paediatrics -> Emergency Medicine

### Source 40: 12 changes
- Anaesthetics -> Leadership & Management: 5
- Anaesthetics -> Medical Education: 3
- Anaesthetics -> Aesthetic & Cosmetic Medicine: 2
- Anaesthetics -> Faculty & Networking: 1
- Anaesthetics -> Research: 1

  - 1996 | Anaesthesia 2027 | Anaesthetics -> Faculty & Networking
  - 2013 | UK Training in Emergency Airway Management (TEAM) | Anaesthetics -> Leadership & Management
  - 2014 | GASagain (Giving Anaesthesia Safely Again) | Anaesthetics -> Research
  - 2015 | Anaesthetic Updates | Anaesthetics -> Aesthetic & Cosmetic Medicine
  - 2016 | Webinar: Getting Ready for the New Final exam | Anaesthetics -> Leadership & Management
  - 2017 | Webinar: Getting Ready for the New Primary exam | Anaesthetics -> Aesthetic & Cosmetic Medicine
  - 2018 | AaE: Advanced Educational Supervision | Anaesthetics -> Medical Education
  - 2019 | AaE: Teaching and training in the workplace | Anaesthetics -> Medical Education
  - 2020 | AaE: Simulation Unplugged | Anaesthetics -> Medical Education
  - 2021 | UK Training in Emergency Airway Management (TEAM) | Anaesthetics -> Leadership & Management

### Source 56: 12 changes
- Obstetrics & Gynaecology -> Women's Health: 10
- Obstetrics & Gynaecology -> Cardiology: 2

  - 2509 | Ultrasound meets MRI in Gynecology | Obstetrics & Gynaecology -> Women's Health
  - 2517 | Mastering Doppler and ultrasound imaging in obstetrics | Obstetrics & Gynaecology -> Women's Health
  - 2522 | Advanced course on gynecological ultrasound | Obstetrics & Gynaecology -> Women's Health
  - 2525 | Ultrasound in the Fetal Cardiovascular Examination 2027 | Obstetrics & Gynaecology -> Cardiology
  - 2531 | Advances in artificial intelligence for gynecological ultrasound in collaboration with IOT | Obstetrics & Gynaecology -> Women's Health
  - 2974 | First trimester fetal malformations | Obstetrics & Gynaecology -> Women's Health
  - 2975 | Emergency Gynecology | Obstetrics & Gynaecology -> Women's Health
  - 3139 | 37th ISUOG World Congress on Ultrasound in Obstetrics and Gynecology | Obstetrics & Gynaecology -> Women's Health
  - 3553 | ISUOG and FMF present: Ultrasound Essentials 2027 | Obstetrics & Gynaecology -> Women's Health
  - 3671 | World Christmas Competition in Gynecological Ultrasound | Obstetrics & Gynaecology -> Women's Health

### Source 61: 12 changes
- Obstetrics & Gynaecology -> Women's Health: 6
- Obstetrics & Gynaecology -> Leadership & Management: 2
- Obstetrics & Gynaecology -> Surgery (General): 2
- Obstetrics & Gynaecology -> GP Training: 1
- Obstetrics & Gynaecology -> Urology: 1

  - 2682 | Joint RCOG/BSGE event: Chronic Pelvic Pain | Obstetrics & Gynaecology -> GP Training
  - 2697 | Urogynae, Urology & Colorectal Procedures Course | Obstetrics & Gynaecology -> Urology
  - 2702 | Endometriosis Enhanced Care Course | Obstetrics & Gynaecology -> Leadership & Management
  - 2703 | Diagnostic Hysteroscopy and Therapeutic Management (London) | Obstetrics & Gynaecology -> Leadership & Management
  - 2704 | 5th International Conference on Gynecology and Obstetrics | Obstetrics & Gynaecology -> Women's Health
  - 3626 | RCOG/BSGE Joint meeting: Diagnostic and Operative Hysteroscopy | Obstetrics & Gynaecology -> Surgery (General)
  - 3627 | RCOG/BSGE Joint meeting: Gynaecological Abdominal Surgery | Obstetrics & Gynaecology -> Women's Health
  - 3629 | RCOG/BSGE Joint meeting: Diagnostic and Operative Hysteroscopy | Obstetrics & Gynaecology -> Surgery (General)
  - 4280 | III Euro Reproduction, Fertility and Gynecology Conference | Obstetrics & Gynaecology -> Women's Health
  - 4282 | 2nd Annual HCA Healthcare UK Robotic Congress in Gynaecology 2027 | Obstetrics & Gynaecology -> Women's Health

### Source 117: 12 changes
- Vascular Surgery -> Surgery (General): 2
- Vascular Medicine -> Leadership & Management: 1
- Trauma Surgery -> Musculoskeletal & Trauma: 1
- Surgical Research -> Research: 1
- Vascular Surgery -> Cardiology: 1
- Vascular Surgery -> GP Training: 1
- Vascular Surgery -> Surgery (RCS): 1
- Vascular -> General Practice: 1
- Vascular Surgery -> Leadership & Management: 1
- Orthopaedic Surgery -> Diabetes & Endocrinology: 1
- Vascular Science -> Research: 1

  - 3315 | 15th MUNICH VASCULAR CONFERENCE (MAC). | Vascular Medicine -> Leadership & Management
  - 3316 | Advanced Cadaveric Trauma Course (ACTS) | Trauma Surgery -> Musculoskeletal & Trauma
  - 3317 | Basic Science Research Skills in Surgery | Surgical Research -> Research
  - 3319 | Leipzig Interventional Course (LINC) 2027 | Vascular Surgery -> Cardiology
  - 3320 | ASPIRE 8 - Preparation for Consultant Interviews & Practice | Vascular Surgery -> GP Training
  - 3321 | ASPIRE 7 - Vascular FRCS Part 2 Exam Preparation Course | Vascular Surgery -> Surgery (RCS)
  - 3326 | The BAS 2027 Annual Conference | Vascular -> General Practice
  - 3327 | ASPIRE 6 - Advanced Vascular Operations | Vascular Surgery -> Leadership & Management
  - 3328 | ASPIRE 4 - Essential Operative Techniques | Vascular Surgery -> Surgery (General)
  - 3618 | Diabetic Foot Principles Course | Orthopaedic Surgery -> Diabetes & Endocrinology

### Source 30: 11 changes
- Geriatrics -> Geriatric Medicine: 2
- Rheumatology -> Musculoskeletal & Trauma: 1
- Neurology -> Leadership & Management: 1
- Hematology -> Allergy & Immunology: 1
- Internal Medicine -> GP Training: 1
- Endocrinology -> Diabetes & Endocrinology: 1
- Dermatology -> Musculoskeletal & Trauma: 1
- Neurology -> Geriatric Medicine: 1
- Rehabilitation Medicine -> Cardiology: 1
- General Medicine -> Wellbeing: 1

  - 1863 | Joint Pain and Swelling | Rheumatology -> Musculoskeletal & Trauma
  - 1873 | Confusion | Neurology -> Leadership & Management
  - 1877 | Red Results: When the Full Blood Count is Off | Hematology -> Allergy & Immunology
  - 1883 | Medical Trainees Conference 2027 | Internal Medicine -> GP Training
  - 1891 | Weight Loss | Endocrinology -> Diabetes & Endocrinology
  - 1895 | Skin Lesions Across the Specialties | Dermatology -> Musculoskeletal & Trauma
  - 1901 | Modern Medicine: Dementia | Neurology -> Geriatric Medicine
  - 1903 | Rehabilitation Medicine | Rehabilitation Medicine -> Cardiology
  - 4246 | Burnout and Wellbeing Webinar | General Medicine -> Wellbeing
  - 4247 | Medicine of Older People | Geriatrics -> Geriatric Medicine

### Source 134: 11 changes
- Rheumatology -> Musculoskeletal & Trauma: 10
- Rheumatology -> Allergy & Immunology: 1

  - 3390 | 12th International Musculoskeletal Ultrasound Course- Intermediate level | Rheumatology -> Musculoskeletal & Trauma
  - 3391 | 12th International Musculoskeletal Ultrasound Course- Basic level | Rheumatology -> Musculoskeletal & Trauma
  - 3392 | Central Eastern European Congress in Rheumatology 2026 (CECR2026) | Rheumatology -> Musculoskeletal & Trauma
  - 3393 | Musculoskeletal Ultrasound in Rheumatology - Intermediate Level Course | Rheumatology -> Musculoskeletal & Trauma
  - 3394 | Musculoskeletal Ultrasound in Rheumatology - Basic Level Course | Rheumatology -> Musculoskeletal & Trauma
  - 3395 | Systematic Autoimmune Rheumatic Disease-Associated Interstitial Lung Disease Symposium Wit | Rheumatology -> Musculoskeletal & Trauma
  - 3398 | 7th EULAR Postgraduate Course for Health Professionals in Rheumatology 2027 | Rheumatology -> Musculoskeletal & Trauma
  - 3399 | 10th EULAR Course on Immunology 2027 | Rheumatology -> Allergy & Immunology
  - 3400 | Basic Ultrasound Course (Adult Rheumatology) | Rheumatology -> Musculoskeletal & Trauma
  - 3405 | 16th EULAR Ultrasound Trainers Course in Rheumatology [TTT] 2027 | Rheumatology -> Musculoskeletal & Trauma

### Source 44: 10 changes
- Leadership & Management -> Wellbeing: 7
- Risk Management -> General Practice: 2
- Professionalism & Ethics -> Wellbeing: 1

  - 2085 | Compassion versus empathy | Professionalism & Ethics -> Wellbeing
  - 2088 | Managing risk for ANPs in primary care | Risk Management -> General Practice
  - 2091 | Wellbeing and Safety by Design | Leadership & Management -> Wellbeing
  - 2101 | Building a feedback culture: addressing performance issues in your team | Leadership & Management -> Wellbeing
  - 2102 | Wellbeing and Safety by Design | Leadership & Management -> Wellbeing
  - 2107 | Wellbeing and Safety by Design | Leadership & Management -> Wellbeing
  - 2108 | Building a feedback culture: addressing performance issues in your team | Leadership & Management -> Wellbeing
  - 2109 | Managing risk for ANPs in primary care | Risk Management -> General Practice
  - 2118 | Wellbeing and Safety by Design | Leadership & Management -> Wellbeing
  - 2121 | Building a feedback culture: addressing performance issues in your team | Leadership & Management -> Wellbeing

### Source 58: 10 changes
- Haematology -> GP Training: 3
- Haematology -> Leadership & Management: 2
- Haematology -> Paediatrics: 1
- Haematology -> Gastroenterology: 1
- Haematology -> Oncology: 1
- Obstetrics -> Women's Health: 1
- Haematology -> Allergy & Immunology: 1

  - 2507 | 2027 BSH Paediatric Special Interest Group Meeting | Haematology -> Paediatrics
  - 2866 | BSG BSH Disorders of Iron Metabolism 2027 | Haematology -> Gastroenterology
  - 3555 | New Consultant's Day 2027 | Haematology -> Leadership & Management
  - 4055 | Multiple Myeloma Preceptorship 2027 | Haematology -> GP Training
  - 4059 | CLL and Lymphomas in Practice Preceptorship 2027 | Haematology -> GP Training
  - 4060 | UCLH: Challenges in MPN - Medical | Haematology -> Leadership & Management
  - 4061 | UCLH: Challenges in MPN - Nursing | Haematology -> Oncology
  - 4063 | OB Shock: Hemorrhage, Hemodynamics & Hemostasis, Advanced Obstetric Workshop | Obstetrics -> Women's Health
  - 4311 | ST3 Mini Induction Workshop | Haematology -> GP Training
  - 4511 | Advancing understanding of Exercise Immunology in CLL | Haematology -> Allergy & Immunology

### Source 65: 10 changes
- Gastroenterology & Hepatology -> Leadership & Management: 3
- Gastroenterology & Hepatology -> Cardiology: 3
- Gastroenterology & Hepatology -> Research: 3
- Gastroenterology & Hepatology -> Oncology: 1

  - 2734 | AASLD – EASL Masterclass 2026 | Gastroenterology & Hepatology -> Leadership & Management
  - 2735 | EASL Liver Cancer Summit 2027 | Gastroenterology & Hepatology -> Oncology
  - 2737 | Infections in advanced chronic liver diseases | Gastroenterology & Hepatology -> Leadership & Management
  - 2739 | Challenges in the treatment of hepatocelular carcinoma | Gastroenterology & Hepatology -> Cardiology
  - 2740 | EASL Bootcamp: bridging the gap between science & medicine in hepatology | Gastroenterology & Hepatology -> Research
  - 2741 | 10th European Club for Liver Cell Biology Meeting | Gastroenterology & Hepatology -> Research
  - 2742 | Portal Hypertension | Gastroenterology & Hepatology -> Cardiology
  - 2743 | EASL Viral HOPE Conference 2027 | Gastroenterology & Hepatology -> Research
  - 3523 | Management of Alpha-1 Antitrypsin Deficiency | Gastroenterology & Hepatology -> Leadership & Management
  - 4242 | Portosinusoidal Vascular Disease (PSVD): From Diagnosis to Therapeutic Decision-Making, In | Gastroenterology & Hepatology -> Cardiology

### Source 7: 9 changes
- Emergency Medicine -> Leadership & Management: 2
- General Medicine -> General Practice: 1
- Paediatric Emergency Medicine -> Paediatrics: 1
- Medical Education and Leadership -> GP Training: 1
- Emergency Medicine -> Women's Health: 1
- Emergency Medicine -> Research: 1
- Emergency Medicine -> Geriatric Medicine: 1
- Paediatric Emergency Medicine -> Mental Health: 1

  - 579 | Annual Conference 2026 Boxset | General Medicine -> General Practice
  - 588 | Paediatric pearls and pitfalls | Paediatric Emergency Medicine -> Paediatrics
  - 589 | How to manage the transition from trainee to consultant: Small step not a giant leap | Medical Education and Leadership -> GP Training
  - 591 | Obstetric medicine for the EM physician | Emergency Medicine -> Women's Health
  - 593 | Retaining ED staff: Policy, practice and research perspectives | Emergency Medicine -> Research
  - 594 | Navigating legal challenges in the ED | Emergency Medicine -> Leadership & Management
  - 779 | Geriatric study day | Emergency Medicine -> Geriatric Medicine
  - 3691 | Leadership in the ED | Emergency Medicine -> Leadership & Management
  - 3734 | Transforming adolescent mental health care in EM | Paediatric Emergency Medicine -> Mental Health

### Source 9: 9 changes
- Obstetrics & Gynaecology -> Leadership & Management: 3
- Obstetrics & Gynaecology -> Women's Health: 3
- Obstetrics & Gynaecology -> GP Training: 2
- Obstetrics & Gynaecology -> Surgery (General): 1

  - 701 | Chronic Pelvic Pain | Obstetrics & Gynaecology -> Leadership & Management
  - 2646 | RCOG Basic Practical Skills Course | Obstetrics & Gynaecology -> GP Training
  - 2898 | National Trainees Conference | Obstetrics & Gynaecology -> GP Training
  - 3083 | RCOG Annual Professional Development Conference | Obstetrics & Gynaecology -> Women's Health
  - 3693 | RCOG Fibroid Summit | Obstetrics & Gynaecology -> Leadership & Management
  - 3754 | RCOG Basic Practical Skills Course | Obstetrics & Gynaecology -> Surgery (General)
  - 3945 | RCOG Scottish Senior Staff Conference | Obstetrics & Gynaecology -> Women's Health
  - 4245 | RCOG Careers Day | Obstetrics & Gynaecology -> Women's Health
  - 4272 | Ultrasound for the Diagnosis of Endometriosis | Obstetrics & Gynaecology -> Leadership & Management

### Source 37: 9 changes
- Colorectal Surgery -> Oncology: 2
- General Surgery -> Faculty & Networking: 1
- Nursing -> Research: 1
- Colorectal Surgery -> Research: 1
- General Surgery -> Research: 1
- General Surgery -> Surgery (General): 1
- Clinical Research -> Research: 1
- Gastroenterology -> Research: 1

  - 1885 | 2026 ALRSGBI Annual Scientific Meeting | General Surgery -> Faculty & Networking
  - 1971 | 7th Global Summit On Nursing Education And Artificial Intelligence | Nursing -> Research
  - 2631 | 2027 Tripartite Colorectal Meeting | Colorectal Surgery -> Research
  - 2879 | Spotlight course | General Surgery -> Research
  - 3033 | Rectal Cancer Imaging - From Detection to Surgical Planning | Colorectal Surgery -> Oncology
  - 3113 | CholeSafe 2 | General Surgery -> Surgery (General)
  - 3760 | European Congress on Advanced Clinical Trials and Clinical Research (Pharma-2027) | (Clini | Clinical Research -> Research
  - 4076 | From Priorities to Protocols: Diverticular Disease Sandpit | Gastroenterology -> Research
  - 4344 | Pelican OReCO 2 (Optimising Rectal Cancer Outcomes) Workshop | Colorectal Surgery -> Oncology

### Source 125: 9 changes
- Obstetrics & Gynaecology -> Women's Health: 4
- Obstetrics & Gynaecology -> Research: 2
- Obstetrics & Gynaecology -> Neurology: 2
- Obstetrics & Gynaecology -> General Practice: 1

  - 3238 | Perinatal Symposium: Current and future management of Perinatal Group B Streptococcus in t | Obstetrics & Gynaecology -> Women's Health
  - 3239 | The ISOM/MOMS International Joint Congress 2026 | Obstetrics & Gynaecology -> Women's Health
  - 3243 | BMFMS Annual Conference 2027 | Obstetrics & Gynaecology -> General Practice
  - 3662 | Birth - Clinical Challenges in Labor & Delivery | Obstetrics & Gynaecology -> Women's Health
  - 3936 | Nursing2027 | 3rd International Summit on Nursing, Midwifery & Healthcare Innovation | Obstetrics & Gynaecology -> Research
  - 3946 | BPNA-BAPM: Fetal & Neonatal Neurology Conference | Obstetrics & Gynaecology -> Neurology
  - 4070 | 2nd Edition of Women's Health World Conference | Obstetrics & Gynaecology -> Women's Health
  - 4088 | Improving Care for Women with Epilepsy in Pregnancy | Obstetrics & Gynaecology -> Neurology
  - 4089 | The Patient Safety Incident Response Framework in Maternity Services | Obstetrics & Gynaecology -> Research

### Source 17: 8 changes
- Oncology -> Men's Health: 3
- Oncology -> Public Health: 1
- Oncology -> Women's Health: 1
- Oncology -> Gastroenterology: 1
- Oncology -> Leadership & Management: 1
- Oncology -> Diabetes & Endocrinology: 1

  - 889 | ESMO Sarcoma and Rare Cancers Congress 2027 | Oncology -> Public Health
  - 894 | ESMO Gynaecological Cancers Congress 2027 | Oncology -> Women's Health
  - 896 | ESMO Gastrointestinal Cancers Congress 2027 | Oncology -> Gastroenterology
  - 1053 | ESMO Preceptorship on Prostate Cancer 2027: Hong Kong SAR | Oncology -> Men's Health
  - 1138 | ESMO Advanced Course on Antibody-Drug Conjugates: Disease-Focused Management and Ongoing D | Oncology -> Leadership & Management
  - 1140 | ESMO Preceptorship on Prostate Cancer 2027: Mexico City | Oncology -> Men's Health
  - 2850 | ESMO Preceptorship on Prostate Cancer 2027: Lugano | Oncology -> Men's Health
  - 3687 | ESMO Preceptorship on Neuroendocrine Tumours (NETs) 2027: Lugano | Oncology -> Diabetes & Endocrinology

### Source 53: 8 changes
- Leadership & Management -> Finance & Pensions: 2
- Leadership & Management -> Research: 2
- Medical Education -> Exam Preparation: 2
- Leadership & Management -> Wellbeing: 1
- Leadership & Management -> Medical Education: 1

  - 2281 | Leading with Financial Literacy | Leadership & Management -> Finance & Pensions
  - 2342 | Leading and Preparing for Change | Leadership & Management -> Wellbeing
  - 2356 | Governance Conference 2026: Governing and Leading Transformation | Leadership & Management -> Finance & Pensions
  - 2358 | Educational Excellence Symposium 2026 | Leadership & Management -> Medical Education
  - 2426 | Employability Symposium 2027 | Leadership & Management -> Research
  - 2448 | Inclusive Pedagogies Symposium 2027 | Leadership & Management -> Research
  - 3071 | Personal Development Course 4 – 26/27 | Medical Education -> Exam Preparation
  - 3073 | Personal Development Course 5 – 26/27 | Medical Education -> Exam Preparation

### Source 121: 8 changes
- Breast Oncology -> Oncology: 3
- Breast Surgery -> Aesthetic & Cosmetic Medicine: 1
- Breast Surgery -> Oncology: 1
- Breast Surgery -> Leadership & Management: 1
- Breast Surgery -> Faculty & Networking: 1
- Breast Surgery -> GP Training: 1

  - 3372 | 9th ABS MDT Meeting - Breast Surgery and Radiotherapy: De-escalation, Precision & Controve | Breast Surgery -> Aesthetic & Cosmetic Medicine
  - 3373 | ABS – OOPS (Oxford Oncoplastic Breast Surgery Course) | Breast Surgery -> Oncology
  - 3374 | Advanced Skills in Breast Disease Management | Breast Surgery -> Leadership & Management
  - 3375 | ABS Conference 2027 | Breast Surgery -> Faculty & Networking
  - 3376 | International Breast Cancer Congress 2027 | Breast Oncology -> Oncology
  - 4062 | Mammary Fold Pre-ABS Meeting | Breast Surgery -> GP Training
  - 4395 | Breast Cancer Family History, Risk and Prevention Study Day | Breast Oncology -> Oncology
  - 4397 | Prevent Breast Cancer Research Conference | Breast Oncology -> Oncology

### Source 36: 7 changes
- Imaging -> Cardiology: 1
- Acute Heart Failure -> Cardiology: 1
- Arrhythmias and Device Therapy -> Primary Care AI / Digital: 1
- Preventive Cardiology -> Cardiology: 1
- Heart Failure -> Cardiology: 1
- Cardio-Oncology -> Oncology: 1
- Cardiovascular Nursing -> Cardiology: 1

  - 1781 | EACVI 2026 | Imaging -> Cardiology
  - 1789 | ESC Acute CardioVascular Care 2027 | Acute Heart Failure -> Cardiology
  - 1792 | EHRA 2027 | Arrhythmias and Device Therapy -> Primary Care AI / Digital
  - 1797 | ESC Preventive Cardiology 2027 | Preventive Cardiology -> Cardiology
  - 1803 | Heart Failure 2027 | Heart Failure -> Cardiology
  - 1809 | ESC Cardio-Oncology 2027 | Cardio-Oncology -> Oncology
  - 1812 | ACNAP 2027 | Cardiovascular Nursing -> Cardiology

### Source 31: 7 changes
- Paediatrics -> GP Training: 1
- Paediatrics -> Exam Preparation: 1
- Paediatrics -> General Practice: 1
- Paediatrics -> Gastroenterology: 1
- Paediatrics -> Cardiology: 1
- Paediatrics -> Respiratory: 1
- Paediatrics -> Dermatology: 1

  - 1820 | Trainee Research Network Education Seminars (TREES) | Paediatrics -> GP Training
  - 2068 | MRCPCH Clinical exam preparation (in-person) | Paediatrics -> Exam Preparation
  - 2847 | NPDA Annual Conference 2027 | Paediatrics -> General Practice
  - 3634 | How to Manage: Gastroenterology | Paediatrics -> Gastroenterology
  - 3638 | How to Manage: Neonatal cardiology | Paediatrics -> Cardiology
  - 3640 | How to Manage: Asthma masterclass | Paediatrics -> Respiratory
  - 4507 | How to Manage: Common Dermatological Problems | Paediatrics -> Dermatology

### Source 76: 7 changes
- Radiology -> Musculoskeletal & Trauma: 7

  - 2913 | Advanced MSK ultrasound course | Radiology -> Musculoskeletal & Trauma
  - 2914 | Introduction to MSK ultrasound course | Radiology -> Musculoskeletal & Trauma
  - 2915 | Advanced MSK ultrasound course | Radiology -> Musculoskeletal & Trauma
  - 2916 | Introduction to MSK ultrasound course | Radiology -> Musculoskeletal & Trauma
  - 4249 | Cadaveric MSK ultrasound guided injection course | Radiology -> Musculoskeletal & Trauma
  - 4251 | Cadaveric foot and ankle MSK ultrasound guided injection course | Radiology -> Musculoskeletal & Trauma
  - 4253 | Cadaveric MSK ultrasound guided injection course | Radiology -> Musculoskeletal & Trauma

### Source 129: 7 changes
- Neurosurgery -> ENT: 2
- Neurosurgery -> Neurology: 1
- Neurosurgery -> Oncology: 1
- Neurosurgery -> Faculty & Networking: 1
- Neurosurgery -> Leadership & Management: 1
- Neurosurgery -> Paediatrics: 1

  - 3291 | Glasgow 2027 | Neurosurgery -> Neurology
  - 3300 | British Skull Base Society Meeting 2027 | Neurosurgery -> Oncology
  - 3489 | The British Neurovascular Group Meeting 2027 | Neurosurgery -> Faculty & Networking
  - 3891 | Queen Square Lateral Skull Base Approaches Course | Neurosurgery -> ENT
  - 4021 | An Introduction to Advanced Techniques in Endoscopic Sinus Surgery | Neurosurgery -> ENT
  - 4024 | Queen Square AVM Convergence Multimodal Management of Cerebral Arteriovenous Malformations | Neurosurgery -> Leadership & Management
  - 4436 | British Paediatric Neurosurgery Group Meeting | Neurosurgery -> Paediatrics

### Source 137: 7 changes
- Obstetrics & Gynaecology -> Sexual & Reproductive Health: 3
- Obstetrics & Gynaecology -> Leadership & Management: 1
- Obstetrics & Gynaecology -> Paediatrics: 1
- Obstetrics & Gynaecology -> Research: 1
- Obstetrics & Gynaecology -> Diabetes & Endocrinology: 1

  - 3422 | Perspectives of reproductive surgeons in endometriosis and adenomyosis | Obstetrics & Gynaecology -> Leadership & Management
  - 3423 | Adolescent fertility and reproductive health: pathways to a healthy future | Obstetrics & Gynaecology -> Paediatrics
  - 3425 | Shaping infertility with minimally invasive surgery | Obstetrics & Gynaecology -> Sexual & Reproductive Health
  - 3426 | Emerging Stem Cell-Based Technologies in Reproductive Medicine: From Bench to Bedside | Obstetrics & Gynaecology -> Sexual & Reproductive Health
  - 3427 | The limits of fertility preservation: dealing with clinical uncertainty | Obstetrics & Gynaecology -> Sexual & Reproductive Health
  - 4204 | In vitro models of implantation and early pregnancy | Obstetrics & Gynaecology -> Research
  - 4235 | Integrating genetics and endocrinology to personalise fertility care | Obstetrics & Gynaecology -> Diabetes & Endocrinology

### Source 139: 7 changes
- Haematology -> Research: 7

  - 3430 | ASH Annual Meeting and Exposition | Haematology -> Research
  - 3431 | Highlights of ASH in North America 2027 (Chicago) | Haematology -> Research
  - 3432 | Highlights of ASH in North America 2027 (New York) | Haematology -> Research
  - 3433 | Highlights of ASH in North America 2027 (Seattle) | Haematology -> Research
  - 3434 | Highlights of ASH in North America 2027 (Washington, DC) | Haematology -> Research
  - 3435 | Highlights of ASH in Asia-Pacific 2027 | Haematology -> Research
  - 3437 | Highlights of ASH in Latin America 2027 | Haematology -> Research

### Source 5: 6 changes
- Musculoskeletal & Trauma -> Leadership & Management: 2
- Dentistry -> GP Training: 1
- Musculoskeletal & Trauma -> GP Training: 1
- Musculoskeletal & Trauma -> Emergency Medicine: 1
- Musculoskeletal & Trauma -> Surgery (RCS): 1

  - 517 | Diploma in Orthodontic Therapy (DipOT) course | Dentistry -> GP Training
  - 518 | Educational supervisor toolkit | Musculoskeletal & Trauma -> GP Training
  - 537 | Pre-Hospital and Emergency Department Resuscitative Thoracotomy (PERT) course 02E | Musculoskeletal & Trauma -> Emergency Medicine
  - 544 | Systematic Training in Acute Illness Recognition and Treatment (START) course 03E | Musculoskeletal & Trauma -> Leadership & Management
  - 547 | Training the Trainers - Developing Educator Skills (TtT) course 03E | Musculoskeletal & Trauma -> Surgery (RCS)
  - 548 | Professional Passport: What makes a successful leader? | Musculoskeletal & Trauma -> Leadership & Management

### Source 73: 6 changes
- Infectious Disease -> Research: 1
- Infectious Disease -> Sexual & Reproductive Health: 1
- Infectious Disease -> Surgery (General): 1
- Infectious Disease -> Musculoskeletal & Trauma: 1
- Infectious Disease -> Leadership & Management: 1
- Infectious Disease -> GP Training: 1

  - 2820 | Encephalitis 2026 | Infectious Disease -> Research
  - 2822 | BIA Dilemmas Day 2027 - Virology & HIV | Infectious Disease -> Sexual & Reproductive Health
  - 3704 | OneTogether UK Expert Conference 2027 | Infectious Disease -> Surgery (General)
  - 3819 | 14th Annual Oxford Bone Infection Conference | Infectious Disease -> Musculoskeletal & Trauma
  - 3957 | ESCV ENNGS Workshop Clinical Genomics and Metagenomics in Transplantation | Infectious Disease -> Leadership & Management
  - 4265 | BIA 29th Annual Scientific Meeting with the Spring Trainee Day 2027 | Infectious Disease -> GP Training

### Source 130: 6 changes
- Gastroenterology & Hepatology -> Gastroenterology: 4
- Gastroenterology & Hepatology -> GP Training: 2

  - 3169 | NGM Question Time - Referring to a Neurogastroenterologist or Neurogastro MDT | Gastroenterology & Hepatology -> Gastroenterology
  - 3170 | IBD 360 2027 | Gastroenterology & Hepatology -> Gastroenterology
  - 3171 | Project 90: Avoiding Burnout - Surviving and Thriving in Gastroenterology | Gastroenterology & Hepatology -> Gastroenterology
  - 3173 | BSG Trainees Management & Leadership Course 2027 | Gastroenterology & Hepatology -> GP Training
  - 3492 | BSG Webinar: #FGGlobal: Perianal Crohns Disease | Gastroenterology & Hepatology -> Gastroenterology
  - 3894 | BSG Trainees Virtual Education Course 2027 | Gastroenterology & Hepatology -> GP Training

### Source 116: 6 changes
- Hand Surgery -> Musculoskeletal & Trauma: 2
- Hand Surgery -> Leadership & Management: 1
- Hand Surgery -> Medical Education: 1
- Hand Surgery -> Research: 1
- Hand Surgery -> Exam Preparation: 1

  - 3304 | Pulvertaft Fracture Fixation Course 2027 | Hand Surgery -> Musculoskeletal & Trauma
  - 3305 | Pulvertaft Wrist Fracture Fixation Course 2027 | Hand Surgery -> Musculoskeletal & Trauma
  - 3306 | Hand & Wrist Arthroplasty Course | Hand Surgery -> Leadership & Management
  - 3661 | BSSH Instructional Course - Nerve and Tendon | Hand Surgery -> Medical Education
  - 3897 | BSSH Scientific Meeting 2027 | Hand Surgery -> Research
  - 4028 | European Board of Hand Surgery (EBHS) Diploma Preparation Course | Hand Surgery -> Exam Preparation

### Source 118: 6 changes
- Urology -> Surgery (RCS): 2
- Urology -> Women's Health: 1
- Urological Surgery -> Urology: 1
- Urology -> Men's Health: 1
- Urology -> Leadership & Management: 1

  - 3347 | Urogynaecology, Urology, Urodynamics & Colorectal Procedures | Urology -> Women's Health
  - 3348 | 15th Techno-urology meeting | Urological Surgery -> Urology
  - 3349 | Retzius Sparing Prostatectomy Course | Urology -> Men's Health
  - 3352 | Newcastle Ureteric Stricture Metal Stent Cadaveric Course | Urology -> Leadership & Management
  - 3636 | The London Spinal Injuries Centre FRCS (Urol) Preparation Series | Urology -> Surgery (RCS)
  - 3887 | FRCS Urol Revision Course Part 2 (March) | Urology -> Surgery (RCS)

### Source 47: 5 changes
- Neurology -> Paediatrics: 1
- Neurology -> Surgery (RCS): 1
- Neurology -> Oncology: 1
- Neurology -> Mental Health: 1
- Neurology -> Surgery (General): 1

  - 2162 | AANS/CNS Section on Pediatric Neurological Surgery Annual Meeting | Neurology -> Paediatrics
  - 4006 | Radiosurgery in Modern Neurosurgery: Essential Insights for Every Neurosurgeon | Neurology -> Surgery (RCS)
  - 4007 | Building a State-of-the-Art SRS Program: Methodologies and Benefits of Uniting Neurosurger | Neurology -> Oncology
  - 4008 | Advancing the Future of Stereotactic Radiosurgery in Neurosurgery | Neurology -> Mental Health
  - 4319 | Beyond Operative Skills: What Will Matter for the Neurosurgeon in 2030 | Neurology -> Surgery (General)

### Source 124: 5 changes
- Radiology -> Faculty & Networking: 2
- Radiology -> Paediatrics: 2
- Radiology -> GP Training: 1

  - 3226 | BSIR Annual Scientific Meeting 2027 | Radiology -> GP Training
  - 3694 | BSIR Nurses & Radiographers CPD Event 2027 | Radiology -> Faculty & Networking
  - 3736 | BSIR Paediatric IR UK Annual Meeting 2027 | Radiology -> Paediatrics
  - 3737 | Vascular Anomalies Annual Meeting 2027 | Radiology -> Faculty & Networking
  - 3738 | Paediatric IR UK and Vascular Anomalies Two-Day Event 2027 | Radiology -> Paediatrics

### Source 127: 5 changes
- Rheumatology -> General Practice: 1
- Rheumatology -> Paediatrics: 1
- Rheumatology -> Research: 1
- Rheumatology -> Musculoskeletal & Trauma: 1
- Rheumatology -> Leadership & Management: 1

  - 3270 | Annual Conference | Rheumatology -> General Practice
  - 3272 | Paediatric trainees annual meeting | Rheumatology -> Paediatrics
  - 3543 | Nailfold capillaroscopy | Rheumatology -> Research
  - 4388 | PMR in practice webinar | Rheumatology -> Musculoskeletal & Trauma
  - 4434 | New Consultants course | Rheumatology -> Leadership & Management

### Source 24: 4 changes
- Medical Education -> Leadership & Management: 4

  - 1169 | Hospital Major Incident Medical Management and Support (HMIMMS) | Medical Education -> Leadership & Management
  - 1170 | Hospital Major Incident Medical Management and Support (HMIMMS) — Team Provider | Medical Education -> Leadership & Management
  - 1171 | Major Incident Medical Management and Support (MIMMS) — 2 Day Course | Medical Education -> Leadership & Management
  - 1172 | Major Incident Medical Management and Support (MIMMS) — Team Provider | Medical Education -> Leadership & Management

### Source 54: 4 changes
- ENT -> Research: 2
- ENT -> Leadership & Management: 1
- ENT -> Paediatrics: 1

  - 2278 | 9th World Congress on Cochlear Implants in Emerging Nations | ENT -> Research
  - 2296 | The 9th International Symposium on Meniere’s Disease and Inner Ear Disorders | ENT -> Leadership & Management
  - 2317 | GICCA 2027 – XII Ibero-American Congress on Cochlear Implants and Related Sciences | ENT -> Research
  - 4108 | ESPO 2027 | ENT -> Paediatrics

### Source 75: 4 changes
- Orthopaedics -> Musculoskeletal & Trauma: 4

  - 2905 | AAOS Orthopaedic Trauma Update in Tactics and Techniques | Orthopaedics -> Musculoskeletal & Trauma
  - 2908 | AAOS 2027 Annual Meeting | Orthopaedics -> Musculoskeletal & Trauma
  - 2909 | AAOS 2028 Annual Meeting | Orthopaedics -> Musculoskeletal & Trauma
  - 3059 | Orthopaedic Practice in 2027: AI, Virtual Care, and the Changing Economics of Musculoskele | Orthopaedics -> Musculoskeletal & Trauma

### Source 79: 4 changes
- Obstetrics & Gynaecology -> Women's Health: 2
- Obstetrics & Gynaecology -> GP Training: 1
- Obstetrics & Gynaecology -> Exam Preparation: 1

  - 2931 | Online Cytology Course for Colposcopists | Obstetrics & Gynaecology -> GP Training
  - 2934 | BSCCP Online OSCE Preparation Course | Obstetrics & Gynaecology -> Exam Preparation
  - 2935 | BSCCP 2027 Annual Scientific Meeting | Obstetrics & Gynaecology -> Women's Health
  - 3061 | Basic Cervical Histopathology Virtual Course 2027 | Obstetrics & Gynaecology -> Women's Health

### Source 133: 4 changes
- Intensive Care Medicine -> Surgery (General): 2
- Intensive Care Medicine -> Emergency Medicine: 1
- Intensive Care Medicine -> Research: 1

  - 3223 | UK Shock 26 | Intensive Care Medicine -> Emergency Medicine
  - 3224 | Inside Intensive Care: Perioperative Management of the Intensive Care Patient | Intensive Care Medicine -> Surgery (General)
  - 3459 | Inside Intensive Care: ICU AHP Research and Quality Improvement in Practice | Intensive Care Medicine -> Research
  - 4112 | Perioperative Care after Emergency Abdominal Surgery: A Multidisciplinary Virtual Study Da | Intensive Care Medicine -> Surgery (General)

### Source 126: 4 changes
- Respiratory -> Leadership & Management: 1
- Respiratory -> Allergy & Immunology: 1
- Respiratory -> Aesthetic & Cosmetic Medicine: 1
- Respiratory -> Paediatrics: 1

  - 3258 | Practical TB Management | Respiratory -> Leadership & Management
  - 3548 | BSACI Global Allergy Online Symposium 2027 | Respiratory -> Allergy & Immunology
  - 3597 | Chest Drain Course | Respiratory -> Aesthetic & Cosmetic Medicine
  - 4194 | ATS International Conference 2027 | Respiratory -> Paediatrics

### Source 128: 4 changes
- Neonatology -> Women's Health: 2
- Neonatology -> Paediatrics: 1
- Neonatology -> Neurology: 1

  - 3287 | Perinatal Symposium: Current and future management of Perinatal Group B Streptococcus in t | Neonatology -> Women's Health
  - 3289 | BAPM Spring Conference 2027 | Neonatology -> Paediatrics
  - 3290 | Neonatal Neurology (NeoNATE) - Bristol | Neonatology -> Neurology
  - 4073 | Perinatal Update 2027 | Neonatology -> Women's Health

### Source 119: 4 changes
- Infection Prevention and Control -> General Practice: 1
- Infection Prevention and Control -> Public Health: 1
- Infection Prevention and Control -> Leadership & Management: 1
- Infection Prevention and Control -> Paediatrics: 1

  - 3365 | HIS Annual Conference (HISCON) 2027 | Infection Prevention and Control -> General Practice
  - 3715 | IPC Training Day - Public Health Aspects of IPC, including implications of travel | Infection Prevention and Control -> Public Health
  - 4185 | Outbreaks training course | Infection Prevention and Control -> Leadership & Management
  - 4257 | IPC Training Day - IPC in adult and paediatric critical care | Infection Prevention and Control -> Paediatrics

### Source 122: 4 changes
- Hepatology -> Faculty & Networking: 1
- Hepatology -> Leadership & Management: 1
- Hepatology -> GP Training: 1
- Hepatology -> Research: 1

  - 3385 | BASL Basic Science Retreat Meeting | Hepatology -> Faculty & Networking
  - 3522 | HCC-UK Annual Meeting | Hepatology -> Leadership & Management
  - 3560 | BASL School of Hepatology (face to face event) Registration now open | Hepatology -> GP Training
  - 4309 | BASL Wilson's Disease Special Interest Group Annual Meeting | Hepatology -> Research

### Source 49: 3 changes
- Pathology -> Women's Health: 2
- Pathology -> Diabetes & Endocrinology: 1

  - 2172 | EScoP Course on Perinatal Pathology | Pathology -> Women's Health
  - 4330 | EScoP Course on Neuroendocrine Pathology | Pathology -> Diabetes & Endocrinology
  - 4331 | EScoP Course on Uropathology | Pathology -> Women's Health

### Source 57: 3 changes
- Quality Improvement & Patient Safety -> Leadership & Management: 3

  - 2488 | Executive Leadership for Quality - Global | Quality Improvement & Patient Safety -> Leadership & Management
  - 3120 | Leading Patient Safety: Essentials for Middle Managers and Directors | Quality Improvement & Patient Safety -> Leadership & Management
  - 3527 | Leading Quality Improvement: Essentials for Managers in Maternal and Infant Health Setting | Quality Improvement & Patient Safety -> Leadership & Management

### Source 2: 3 changes
- Dentistry -> Faculty & Networking: 1
- Surgery -> Surgery (General): 1
- Surgery -> Leadership & Management: 1

  - 2632 | SAS Conference 2027 | Dentistry -> Faculty & Networking
  - 3066 | Interview Skills Masterclass Part 1: Understanding the Interview and Optimising Performanc | Surgery -> Surgery (General)
  - 4414 | Interview Skills Masterclass Part 2: Building Strong Answers: Clinical, Portfolio, Managem | Surgery -> Leadership & Management

### Source 62: 3 changes
- Cardiology -> GP Training: 1
- Cardiology -> Research: 1
- Cardiology -> Leadership & Management: 1

  - 2710 | BCIS Structural Trainees Course | Cardiology -> GP Training
  - 3064 | BCIS Education Forum — P4 Trial & CT guided PCI | Cardiology -> Research
  - 4237 | BCIS Education Forum — CORONARY SINUS REDUCERS & MANAGEMENT OF REFRACTORY ANGINA | Cardiology -> Leadership & Management

### Source 66: 3 changes
- Plastic Surgery -> Research: 1
- Plastic Surgery -> ENT: 1
- Plastic Surgery -> Surgery (RCS): 1

  - 2760 | The Surgical Research Society - 2027 Annual Meeting | Plastic Surgery -> Research
  - 2762 | National Microvascular Course - Newcastle | Plastic Surgery -> ENT
  - 4025 | West Midland FRCS Plast Viva Course 2027 | Plastic Surgery -> Surgery (RCS)

### Source 77: 3 changes
- Endocrinology -> Diabetes & Endocrinology: 3

  - 2920 | ENDO 2027 | Endocrinology -> Diabetes & Endocrinology
  - 2921 | ENDO 2028 | Endocrinology -> Diabetes & Endocrinology
  - 2922 | ENDO 2029 | Endocrinology -> Diabetes & Endocrinology

### Source 74: 3 changes
- Acute Medicine -> Leadership & Management: 1
- Acute Medicine -> Dermatology: 1
- Acute Medicine -> Medical Education: 1

  - 3683 | SAM/FPM Joint Meeting, 11 February 2027, London | Acute Medicine -> Leadership & Management
  - 3714 | Patient Focused Photography course, multiple dates/locations | Acute Medicine -> Dermatology
  - 3892 | FAMUS Course, 23 January 2027, Birmingham | Acute Medicine -> Medical Education

### Source 33: 3 changes
- Public Health -> Research: 1
- Public Health -> Geriatric Medicine: 1
- Public Health -> Paediatrics: 1

  - 3684 | CHAD/FPH Webinar -  Shifting the focus from repeat food bank use to a 'more-than-food' app | Public Health -> Research
  - 4071 | The Frailty and Dementia Modern Service Framework (MSF): Implications for Public Health | Public Health -> Geriatric Medicine
  - 4072 | Public Health and Children, Young People and Families Social Care SIG: Launch Event | Public Health -> Paediatrics

### Source 157: 3 changes
- Aesthetic & Cosmetic Medicine -> Dermatology: 3

  - 3800 | IMCAS World 2027 | Aesthetic & Cosmetic Medicine -> Dermatology
  - 3802 | IMCAS Asia 2027 | Aesthetic & Cosmetic Medicine -> Dermatology
  - 3803 | IMCAS China 2027 | Aesthetic & Cosmetic Medicine -> Dermatology

### Source 159: 3 changes
- Neurosurgery -> Oncology: 2
- Neurosurgery -> Surgery (RCS): 1

  - 3974 | 3rd Oporto Microneurosurgical Course | Neurosurgery -> Surgery (RCS)
  - 3976 | Mistakes on the Lake 2027 – A Course on Complications in Neurosurgery | Neurosurgery -> Oncology
  - 3978 | Nuclear Medicine and Neuro-Oncology Society (NMN) Meeting | Neurosurgery -> Oncology

### Source 38: 2 changes
- General Surgery -> Faculty & Networking: 1
- Emergency General Surgery -> Surgery (General): 1

  - 1780 | ASGBI International Surgical Congress 2028 | General Surgery -> Faculty & Networking
  - 1790 | EGS Symposium 2027 | Emergency General Surgery -> Surgery (General)

### Source 18: 2 changes
- Oncology -> Paediatrics: 1
- Oncology -> Men's Health: 1

  - 1943 | AACR Pediatric Cancer Conference | Oncology -> Paediatrics
  - 4375 | AACR Special Conference in Cancer Research: Prostate Cancer | Oncology -> Men's Health

### Source 39: 2 changes
- Sexual and Reproductive Health -> Women's Health: 1
- Primary Care -> Women's Health: 1

  - 1980 | Shaping the Future of Women’s Health in Scotland | Sexual and Reproductive Health -> Women's Health
  - 4352 | CoSRH Essentials of Menopause Care course | Primary Care -> Women's Health

### Source 41: 2 changes
- Intensive Care Medicine -> Emergency Medicine: 1
- Intensive Care Medicine -> Leadership & Management: 1

  - 1990 | UK SHOCK 2026 | Intensive Care Medicine -> Emergency Medicine
  - 3893 | College of ICM Clinical Leads Meeting 2027 | Intensive Care Medicine -> Leadership & Management

### Source 32: 2 changes
- Ophthalmology -> Research: 1
- Medical Education -> GP Training: 1

  - 2577 | Research changes lives (two days) | Ophthalmology -> Research
  - 2870 | Train the Trainer:  Senior Trainee and SAS Supervision | Medical Education -> GP Training

### Source 68: 2 changes
- Palliative Medicine -> Oncology: 2

  - 2774 | Stuck for ideas? A practical guide to introducing new therapeutic options | Palliative Medicine -> Oncology
  - 2776 | Palliative Care Congress 2027 | Palliative Medicine -> Oncology

### Source 85: 2 changes
- Anaesthetics -> Research: 1
- Anaesthetics -> Primary Care AI / Digital: 1

  - 2986 | Masterclass in Statistics and Research Methodology 2027 | Anaesthetics -> Research
  - 4005 | Patient Safety and Quality Masterclass 2027 | Anaesthetics -> Primary Care AI / Digital

### Source 87: 2 changes
- Gastroenterology & Hepatology -> Cardiology: 1
- Gastroenterology & Hepatology -> Gastroenterology: 1

  - 3022 | 2027 Spring Emerging Topic Conference: ACLF & Portal Hypertension — From Mechanism to Mast | Gastroenterology & Hepatology -> Cardiology
  - 3497 | Digestive Disease Week® 2027 | Gastroenterology & Hepatology -> Gastroenterology

### Source 158: 2 changes
- Orthopaedics -> Research: 1
- Orthopaedics -> Musculoskeletal & Trauma: 1

  - 3805 | The ORS-ISTS Global Summit on Tendon Research 2027 | Orthopaedics -> Research
  - 3806 | ORS Musculoskeletal Biology Workshop 2027 | Orthopaedics -> Musculoskeletal & Trauma

### Source 171: 2 changes
- ENT -> Diabetes & Endocrinology: 1
- ENT -> Research: 1

  - 4366 | Head & Neck Spring Meeting 2027 - Update on the Management of Thyroid Cancer | ENT -> Diabetes & Endocrinology
  - 4369 | BOARS Research Training Event 2027 | ENT -> Research

### Source 172: 2 changes
- Trauma & Orthopaedics -> Musculoskeletal & Trauma: 1
- Trauma & Orthopaedics -> Research: 1

  - 4372 | Trauma Symposium 2027 | Trauma & Orthopaedics -> Musculoskeletal & Trauma
  - 4373 | BHS Annual Meeting 2027 | Trauma & Orthopaedics -> Research

### Source 8: 1 changes
- Emergency Medicine -> General Practice: 1

  - 599 | RCEM Annual Conference 2027 | Emergency Medicine -> General Practice

### Source 10: 1 changes
- Obstetrics & Gynaecology -> Women's Health: 1

  - 630 | RCOG World Congress 2027 | Obstetrics & Gynaecology -> Women's Health

### Source 16: 1 changes
- Oncology -> Gastroenterology: 1

  - 899 | 2027 ASCO Gastrointestinal Cancers Symposium | Oncology -> Gastroenterology

### Source 19: 1 changes
- Radiation Oncology -> Oncology: 1

  - 925 | ESTRO 2027 | Radiation Oncology -> Oncology

### Source 21: 1 changes
- Gynaecological Oncology -> Women's Health: 1

  - 1097 | ESGO 2027 Congress | Gynaecological Oncology -> Women's Health

### Source 14: 1 changes
- Oncology -> General Practice: 1

  - 1628 | 25th BTOG Annual Conference 2027 | Oncology -> General Practice

### Source 22: 1 changes
- Gynaecological Oncology -> Women's Health: 1

  - 2035 | Related content | Gynaecological Oncology -> Women's Health

### Source 42: 1 changes
- Vision Research -> Research: 1

  - 2053 | ARVO Annual Meeting 2027 | Vision Research -> Research

### Source 55: 1 changes
- Infectious Diseases -> Infectious Disease: 1

  - 2228 | IDWeek 2027 | Infectious Diseases -> Infectious Disease

### Source 69: 1 changes
- Nephrology -> Public Health: 1

  - 2791 | 2027 CME “Introductory Course on Epidemiology” by the ERA Registry | Nephrology -> Public Health

### Source 70: 1 changes
- Emergency Medicine -> Paediatrics: 1

  - 2793 | PAEDIATRIC EMERGENCY MEDICINE - The Crash Course | Emergency Medicine -> Paediatrics

### Source 81: 1 changes
- Dermatology -> Faculty & Networking: 1

  - 2953 | EADV Symposium 2027 | Dermatology -> Faculty & Networking

### Source 83: 1 changes
- Aesthetic & Cosmetic Medicine -> Dentistry: 1

  - 2958 | Advanced Toxin & Cannula Skills Course | Aesthetic & Cosmetic Medicine -> Dentistry

### Source 84: 1 changes
- Pathology -> Women's Health: 1

  - 2966 | Symposium on Gynaecological Pathology | Pathology -> Women's Health

### Source 99: 1 changes
- Radiology -> Research: 1

  - 3008 | ECR 2027 | Radiology -> Research

### Source 102: 1 changes
- Digital Health -> Primary Care AI / Digital: 1

  - 3020 | ViVE 2027 | Digital Health -> Primary Care AI / Digital

### Source 89: 1 changes
- Radiology -> Oncology: 1

  - 3028 | UKIO 2027 | Radiology -> Oncology

### Source 46: 1 changes
- Surgery (General) -> Diabetes & Endocrinology: 1

  - 3085 | BAETS 2027 Annual Scientific Meeting | Surgery (General) -> Diabetes & Endocrinology

### Source 91: 1 changes
- Neurology -> Allergy & Immunology: 1

  - 3088 | ECTRIMS 2027: HOME | ECTRIMS | Neurology -> Allergy & Immunology

### Source 104: 1 changes
- Neurology -> Geriatric Medicine: 1

  - 3142 | AAIC 2027 | Neurology -> Geriatric Medicine

### Source 110: 1 changes
- Paediatric Neurology -> General Practice: 1

  - 3147 | BPNA Conference 2027 | Paediatric Neurology -> General Practice

### Source 114: 1 changes
- Gastroenterology -> Research: 1

  - 3151 | UEG Week 2028 | Gastroenterology -> Research

### Source 135: 1 changes
- Cardiology -> Faculty & Networking: 1

  - 3414 | AVAM | Cardiology -> Faculty & Networking

### Source 155: 1 changes
- Cardiology -> General Practice: 1

  - 3768 | BCS Annual Conference 2027 | Cardiology -> General Practice

### Source 148: 1 changes
- Aesthetic Medicine -> Aesthetic & Cosmetic Medicine: 1

  - 3809 | AMWC 2027 | Aesthetic Medicine -> Aesthetic & Cosmetic Medicine

### Source 150: 1 changes
- Paediatric Endocrinology -> Diabetes & Endocrinology: 1

  - 3811 | BSPED Annual Meeting 2026 | Paediatric Endocrinology -> Diabetes & Endocrinology

### Source 151: 1 changes
- Digital Health -> Primary Care AI / Digital: 1

  - 3812 | Digital Health Rewired 2027 | Digital Health -> Primary Care AI / Digital

### Source 152: 1 changes
- Rheumatology -> Musculoskeletal & Trauma: 1

  - 3813 | ACR Convergence 2027 | Rheumatology -> Musculoskeletal & Trauma

### Source 153: 1 changes
- Respiratory Medicine -> Respiratory: 1

  - 3814 | ATS International Conference 2027 | Respiratory Medicine -> Respiratory

### Source 161: 1 changes
- Neurosurgery -> Oncology: 1

  - 3989 | 2027 International Neurosurgical Oncology Congress | Neurosurgery -> Oncology

### Source 43: 1 changes
- HIV Prevention Research -> Sexual & Reproductive Health: 1

  - 4074 | HIV Science Geneva 2027 | HIV Prevention Research -> Sexual & Reproductive Health

### Source 156: 1 changes
- Multi-specialty -> Surgery (General): 1

  - 4180 | GIRFT webinar: strengthening the delivery of bariatric services in England | Multi-specialty -> Surgery (General)

### Source 166: 1 changes
- Digital Health -> Primary Care AI / Digital: 1

  - 4221 | HIMSS Global Health Conference & Exhibition 2027 | Digital Health -> Primary Care AI / Digital

### Source 167: 1 changes
- Orthopaedics -> Musculoskeletal & Trauma: 1

  - 4222 | ESSKA Congress 2028 | Orthopaedics -> Musculoskeletal & Trauma

### Source 88: 1 changes
- Orthopaedics -> GP Training: 1

  - 4325 | BOA Annual Congress | Orthopaedics -> GP Training
