# Mifflin-St Jeor : métabolisme de base en kcal/jour
def calc_bmr(weight_kg, height_cm, age, sex):
    base = 10 * weight_kg + 6.25 * height_cm - 5 * age
    return round(base + (5 if sex == "homme" else -161))

# Facteurs volontairement bas : les entraînements sont comptés à part,
# sinon on les compterait deux fois.
ACTIVITY_FACTORS = {
    "sedentaire": 1.2,   # bureau, peu de marche
    "actif": 1.3,        # debout / marche dans la journée
    "tres_actif": 1.4,   # travail physique
}

def calc_base_daily(profile):
    bmr = calc_bmr(profile["weight_kg"], profile["height_cm"],
                   profile["age"], profile["sex"])
    return bmr, round(bmr * ACTIVITY_FACTORS[profile["activity_level"]])