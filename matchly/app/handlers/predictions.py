from datetime import date

from aiogram import F, Router
from aiogram.types import CallbackQuery

from app.handlers.helpers import render
from app.keyboards.main import back_button
from app.keyboards.matches import match_details
from app.services.prediction_service import PredictionService
from app.utils.callbacks import integer
from app.utils.localization import translate

router = Router(name="predictions")


@router.callback_query(F.data == "menu:predictions")
async def predictions_menu(callback: CallbackQuery, language: str) -> None:
    await callback.answer()
    await render(callback, translate(language, "predictions.title"), back_button(language))


@router.callback_query(F.data.startswith("prediction:view:"))
async def view_prediction(callback: CallbackQuery, predictions: PredictionService, language: str) -> None:
    values = (callback.data or "").split(":")
    match_id, day = integer(values[2]), values[3]
    date.fromisoformat(day)
    await callback.answer()
    text = await predictions.prediction_text(match_id)
    await render(callback, text, match_details(match_id, day, language))
