"""Every inference rule fires on at least one input (third review, REPORT §6.14).

Before, 13 of the 85 rules never fired on any corpus input and 12 were named in no test, so a typo in a
rule's condition would have gone unnoticed. This table gives each rule one plain English trigger; a rule
added without a trigger fails `test_every_rule_has_a_trigger`.
"""
from __future__ import annotations

import pytest

# rule id → (text, patient fields)
TRIGGERS = {
    "RF_AIRWAY_BREATHING": ("His lips are turning blue", {}),
    "RF_UNCONSCIOUS": ("She is unconscious and not responding", {}),
    "RF_ANAPHYLAXIS": ("I think it is anaphylaxis", {}),
    "RF_ANGIOEDEMA_WITH_RESP": ("My lips and tongue are swollen and I am short of breath", {}),
    "RF_ANAPHYLAXIS_EXPOSURE": ("Stung by a wasp and now wheezing", {}),
    "RF_ANGIOEDEMA": ("My tongue is swollen", {}),
    "NEURO_STROKE_MULTI": ("His face is drooping and his speech is slurred", {}),
    "NEURO_STROKE_SINGLE": ("My speech is slurred", {}),
    "NEURO_THUNDERCLAP": ("Sudden severe headache", {}),
    "NEURO_WORST_HEADACHE": ("The worst headache of my life", {}),
    "NEURO_HEADACHE_RED_FLAGS": ("Headache and I feel confused", {}),
    "NEURO_SEIZURE": ("He had a seizure", {}),
    "NEURO_SYNCOPE_CARDIAC": ("I fainted and had palpitations", {}),
    "CARDIO_ACS_HIGH_RISK": ("Chest pain, sweating and nausea", {}),
    "CARDIO_ACS_SUSPECTED": ("Chest pain and nausea", {}),
    "CARDIO_RADIATING_CHEST_PAIN": ("Chest pain radiating to my left arm", {}),
    "CARDIO_CHEST_PAIN_ADULT": ("Chest pain", {"age_years": 50}),
    "CARDIO_CHEST_PAIN_COMORBID": ("Chest pain", {"comorbidities": ["diabetes"]}),
    "CARDIO_PE_PATTERN": ("My leg is swollen and I am short of breath", {}),
    "RESP_SEVERE_DYSPNEA": ("Severe shortness of breath", {}),
    "RESP_DYSPNEA_CHRONIC_LUNG": ("I am wheezing", {"comorbidities": ["asthma"]}),
    "RESP_DYSPNEA_WHEEZE": ("Short of breath and wheezing", {}),
    "RESP_HEMOPTYSIS_DYSPNEA": ("Coughing up blood and short of breath", {}),
    "INF_MENINGITIS_FULL": ("Fever, a rash and a stiff neck", {}),
    "INF_NON_BLANCHING_RASH_FEVER": ("Fever and a rash that does not fade under a glass", {}),
    "SKIN_NON_BLANCHING_RASH": ("Petechiae on his legs", {}),
    "INF_MENINGISM": ("Fever and a stiff neck", {}),
    "INF_SEPSIS_ALTERED_MENTAL": ("Fever and he is confused", {}),
    "INF_FEVER_IMMUNOCOMPROMISED": ("I have a fever", {"comorbidities": ["immunocompromised"]}),
    "INF_HIGH_FEVER": ("Temperature 39.8", {}),
    "INF_HYPERPYREXIA": ("Temperature 41.2", {}),
    "INF_FEVER_ELDERLY_DYSPNEA": ("Fever and short of breath", {"age_years": 75}),
    "PED_FEVER_UNDER_3M": ("Fever", {"age_years": 0.1}),
    "PED_FEVER_UNDER_1Y": ("Fever", {"age_years": 0.6}),
    "PED_LETHARGIC_CHILD": ("He is very drowsy", {"age_years": 3}),
    "PED_GASTROENTERITIS": ("Vomiting and diarrhoea", {"age_years": 3}),
    "PED_DYSPNEA_INFANT": ("Short of breath", {"age_years": 0.5}),
    "GER_AGE_65": ("Back pain", {"age_years": 70}),
    "GER_AGE_80": ("Back pain", {"age_years": 85}),
    "GER_HEAD_INJURY_ELDERLY": ("I hit my head", {"age_years": 80}),
    "DM_METABOLIC_RISK": ("Vomiting", {"comorbidities": ["diabetes"]}),
    "CARDIAC_HX_ARRHYTHMIA": ("Palpitations", {"comorbidities": ["heart_disease"]}),
    "OBS_BLEEDING_OR_PAIN": ("Vaginal bleeding", {"pregnant": True, "sex": "female"}),
    "OBS_PREECLAMPSIA": ("Headache and blurred vision", {"pregnant": True, "sex": "female"}),
    "OBS_ECLAMPSIA": ("She had a seizure", {"pregnant": True, "sex": "female"}),
    "BLEED_SHOCK_SIGNS": ("Vaginal bleeding and I fainted", {}),
    "GI_BLEED_SHOCK_SIGNS": ("Black tarry stools and I feel dizzy", {}),
    "BLEED_WITH_DIZZINESS": ("Nosebleed and dizziness", {}),
    "BLEED_HEAVY_SHOCK_SIGNS": ("Heavy bleeding and dizziness", {}),
    "BLEED_UNCONTROLLED_SHOCK_SIGNS": ("The bleeding won't stop and I feel dizzy", {}),
    "GI_UPPER_BLEED": ("I am vomiting blood", {}),
    "BLEED_SEVERE": ("Severe bleeding from my leg", {}),
    "BLEED_UNCONTROLLED": ("The wound keeps bleeding and won't stop", {}),
    "ABD_SURGICAL": ("Abdominal pain, fever and vomiting", {}),
    "TRAUMA_HEAD_RED_FLAGS": ("I hit my head and vomited", {}),
    "TRAUMA_SEVERE": ("Severe burn on my arm", {}),
    "TRAUMA_PENETRATING": ("He was stabbed", {}),
    "TRAUMA_HIGH_ENERGY": ("He fell from the roof and broke his leg", {}),
    "TOX_POISONING": ("She swallowed bleach", {}),
    "MH_SUICIDE_RISK": ("I want to kill myself", {}),
    "MH_SUICIDE_ATTEMPT": ("She took too many pills because she wanted to kill herself", {}),
    "RF_AIRWAY_OBSTRUCTION": ("He is choking and can't breathe", {}),
    "RF_CHOKING": ("She is choking on food", {}),
    "NEURO_STATUS_EPILEPTICUS": ("He has been seizing for 10 minutes and it won't stop", {}),
    "CARDIO_PATIENT_REPORTED_MI": ("I think I am having a heart attack", {}),
    "NEURO_PATIENT_REPORTED_STROKE": ("I think she is having a stroke", {}),
    "NEURO_REPORTED_STROKE_WITH_SIGN": ("I think he is having a stroke, his face is drooping", {}),
    "OBS_POSTPARTUM_BLEEDING": ("Bleeding", {"postpartum": True, "sex": "female"}),
    "OBS_POSTPARTUM_HAEMORRHAGE_SEVERE": ("Heavy bleeding", {"postpartum": True, "sex": "female"}),
    "RESP_SEVERE_ASTHMA": ("Severe wheezing", {}),
    "GU_RENAL_COLIC": ("Flank pain and blood in my urine", {}),
    "GU_SEVERE_FLANK_PAIN": ("Severe flank pain", {}),
    "GI_DEHYDRATION_WITH_LOSSES": ("I am dehydrated and have diarrhoea", {}),
    "RF_TRISMUS": ("I can't open my mouth", {}),
    "VASC_SUSPECTED_DVT": ("My calf is swollen and painful", {}),
    "VASC_DVT_WITH_RISK": ("My leg is swollen since my operation", {}),
    "SKIN_CELLULITIS_FEVER": ("My leg is red and swollen and I have a fever", {}),
    "INF_MALARIA_RISK": ("Fever after a trip to a malaria area", {}),
    "RESP_LRTI_OLDER_ADULT": ("Cough and fever", {"age_years": 70}),
    "MSK_BACK_PAIN_NEURO": ("Back pain and numbness in my legs", {}),
    "PED_BLOODY_DIARRHOEA": ("Diarrhoea with blood in the stool", {"age_years": 4}),
    "NEURO_PARAPARESIS": ("I can't move my legs", {}),
    "TRAUMA_NEURO_DEFICIT": ("After the injury my legs are numb", {}),
    "NEURO_SUDDEN_VISION_LOSS": ("Sudden loss of vision", {}),
    "DM_ALTERED_CONSCIOUSNESS": ("He is confused", {"comorbidities": ["diabetes"]}),
    "GU_ACUTE_SCROTUM": ("Sudden testicular pain", {}),
    "ENT_EPISTAXIS_PERSISTENT": ("My nosebleed won't stop", {}),
    "TOX_SNAKE_BITE": ("Bitten by a snake", {}),
    "TRAUMA_ELECTRICAL": ("He got an electric shock", {}),
    "ENV_HEAT_STROKE": ("I think it is heat stroke", {}),
    "OBS_REDUCED_FETAL_MOVEMENT": ("The baby is moving less", {"pregnant": True, "sex": "female"}),
    "OBS_WATERS_BROKEN": ("My waters broke", {"pregnant": True, "sex": "female"}),
    "OBS_LABOUR": ("I have contractions", {"pregnant": True, "sex": "female"}),
    "MH_SEXUAL_ASSAULT": ("I was raped", {}),
    "MH_SELF_HARM": ("I cut my wrists", {}),
    "MH_SELF_HARM_BLEEDING": ("I cut my wrists and the bleeding won't stop", {}),
    # r8 (fourth review, REPORT §6.15)
    "VASC_TEARING_PAIN": ("Sudden tearing pain between my shoulder blades", {"age_years": 65}),
    "PED_BILIOUS_VOMITING": ("My baby has been vomiting green", {"age_years": 0.5}),
    "GI_BILIOUS_VOMITING": ("I keep vomiting green bile", {"age_years": 40}),
    "ENT_AIRWAY_COMPROMISE": ("Sore throat, I can't swallow my own spit", {}),
    "TRAUMA_DEFORMITY": ("I fell and my wrist looks bent the wrong way", {}),
    "GU_URINARY_RETENTION": ("I can't pee since this morning", {"age_years": 70, "sex": "male"}),
}


def test_every_rule_has_a_trigger(kb):
    assert set(TRIGGERS) == {r.id for r in kb.rules.rules}


@pytest.mark.parametrize("rule_id", sorted(TRIGGERS))
def test_rule_fires(assess, rule_id):
    text, fields = TRIGGERS[rule_id]
    result = assess(text, **fields)
    assert rule_id in {r.id for r in result.fired_rules}, (
        f"{text!r}: fired {[r.id for r in result.fired_rules]}, findings {[f.key for f in result.findings]}")
