from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from datetime import date

from app.database import supabase

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")

SEXES = {"homme", "femme"}
ACTIVITY_FACTORS = {
    "sedentaire": 1.2,
    "actif": 1.3,
    "tres_actif": 1.4,
}
GOALS = {"maintien", "perte", "prise"}


def calc_bmr(weight_kg, height_cm, age, sex):
    """Métabolisme de base (Mifflin-St Jeor), en kcal/jour."""
    base = 10 * weight_kg + 6.25 * height_cm - 5 * age
    return round(base + (5 if sex == "homme" else -161))


@router.get("/energy/profile")
def energy_profile_page(request: Request):
    user_id = request.session.get("user_id")
    if not user_id:
        return RedirectResponse(url="/login", status_code=303)

    rows = supabase.table("energy_profiles").select("*").eq("user_id", user_id).execute().data
    profile = rows[0] if rows else None

    bmr = base_daily = None
    if profile:
        bmr = calc_bmr(float(profile["weight_kg"]), profile["height_cm"],
                       profile["age"], profile["sex"])
        base_daily = round(bmr * ACTIVITY_FACTORS[profile["activity_level"]])

    return templates.TemplateResponse(
        request=request,
        name="energy_profile.html",
        context={"profile": profile, "bmr": bmr, "base_daily": base_daily},
    )


@router.post("/energy/profile")
def energy_profile_save(
    request: Request,
    weight_kg: float = Form(...),
    height_cm: int = Form(...),
    age: int = Form(...),
    sex: str = Form(...),
    activity_level: str = Form(...),
    goal: str = Form("maintien"),
):
    user_id = request.session.get("user_id")
    if not user_id:
        return RedirectResponse(url="/login", status_code=303)

    valid = (
        30 <= weight_kg <= 250
        and 100 <= height_cm <= 250
        and 14 <= age <= 100
        and sex in SEXES
        and activity_level in ACTIVITY_FACTORS
        and goal in GOALS
    )
    if not valid:
        print("ENERGY PROFILE : valeurs refusées par la validation")
        return RedirectResponse(url="/energy/profile", status_code=303)

    try:
        supabase.table("energy_profiles").upsert({
            "user_id": user_id,
            "weight_kg": weight_kg,
            "height_cm": height_cm,
            "age": age,
            "sex": sex,
            "activity_level": activity_level,
            "goal": goal,
        }, on_conflict="user_id").execute()
    except Exception as e:
        print("ERREUR ENERGY PROFILE :", e)

    return RedirectResponse(url="/energy/profile", status_code=303)
SPORTS = {
    "course": "Course à pied",
    "trail": "Trail",
    "velo": "Vélo",
    "marche": "Marche / rando",
    "autre": "Autre",
}
INTENSITIES = {"facile": "Facile", "modere": "Modéré", "dur": "Dur"}

# MET = coût énergétique de l'effort (valeurs moyennes)
MET = {
    "course": {"facile": 8, "modere": 10, "dur": 12},
    "trail": {"facile": 7.5, "modere": 9, "dur": 11},
    "velo": {"facile": 6, "modere": 8, "dur": 11},
    "marche": {"facile": 3.5, "modere": 4.5, "dur": 6},
    "autre": {"facile": 4, "modere": 6, "dur": 8},
}


def calc_activity_kcal(sport, intensity, weight_kg, duration_min):
    """Calories = MET x poids (kg) x durée (h)."""
    return round(MET[sport][intensity] * weight_kg * duration_min / 60)


@router.get("/energy/activities")
def activities_page(request: Request):
    user_id = request.session.get("user_id")
    if not user_id:
        return RedirectResponse(url="/login", status_code=303)

    rows = supabase.table("energy_profiles").select("*").eq("user_id", user_id).execute().data
    if not rows:
        return RedirectResponse(url="/energy/profile", status_code=303)
    profile = rows[0]

    activities = (
        supabase.table("energy_activities").select("*")
        .eq("user_id", user_id)
        .order("day", desc=True)
        .order("created_at", desc=True)
        .limit(50)
        .execute().data
    )

    today = date.today().isoformat()
    bmr = calc_bmr(float(profile["weight_kg"]), profile["height_cm"],
                   profile["age"], profile["sex"])
    base_daily = round(bmr * ACTIVITY_FACTORS[profile["activity_level"]])
    today_kcal = sum(a["calories"] for a in activities if a["day"] == today)

    return templates.TemplateResponse(
        request=request,
        name="energy_activities.html",
        context={
            "activities": activities,
            "today": today,
            "base_daily": base_daily,
            "today_kcal": today_kcal,
            "total_today": base_daily + today_kcal,
            "sports": SPORTS,
            "intensities": INTENSITIES,
        },
    )


@router.post("/energy/activities/add")
def activities_add(
    request: Request,
    day: str = Form(...),
    sport: str = Form(...),
    intensity: str = Form(...),
    duration_min: float = Form(...),
    distance_km: float = Form(0),
    elevation_m: float = Form(0),
):
    user_id = request.session.get("user_id")
    if not user_id:
        return RedirectResponse(url="/login", status_code=303)

    rows = supabase.table("energy_profiles").select("weight_kg").eq("user_id", user_id).execute().data
    if not rows:
        return RedirectResponse(url="/energy/profile", status_code=303)
    weight_kg = float(rows[0]["weight_kg"])

    try:
        day_value = date.fromisoformat(day).isoformat()
    except ValueError:
        return RedirectResponse(url="/energy/activities", status_code=303)

    valid = (
        sport in SPORTS
        and intensity in INTENSITIES
        and 1 <= duration_min <= 1500
        and 0 <= distance_km <= 1000
        and 0 <= elevation_m <= 20000
    )
    if not valid:
        return RedirectResponse(url="/energy/activities", status_code=303)

    try:
        supabase.table("energy_activities").insert({
            "user_id": user_id,
            "day": day_value,
            "sport": sport,
            "intensity": intensity,
            "duration_min": duration_min,
            "distance_km": distance_km or None,
            "elevation_m": elevation_m or None,
            "calories": calc_activity_kcal(sport, intensity, weight_kg, duration_min),
            "source": "manuel",
        }).execute()
    except Exception as e:
        print("ERREUR ACTIVITES :", e)

    return RedirectResponse(url="/energy/activities", status_code=303)


@router.post("/energy/activities/{activity_id}/delete")
def activities_delete(request: Request, activity_id: int):
    user_id = request.session.get("user_id")
    if not user_id:
        return RedirectResponse(url="/login", status_code=303)
    supabase.table("energy_activities").delete().eq("id", activity_id).eq("user_id", user_id).execute()
    return RedirectResponse(url="/energy/activities", status_code=303)