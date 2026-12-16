from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def pagination(prefix: str, page: int, has_more: bool, back: str) -> InlineKeyboardMarkup:
    navigation = []
    if page > 0:
        navigation.append(InlineKeyboardButton(text="‹ Previous", callback_data=f"{prefix}:{page - 1}"))
    if has_more:
        navigation.append(InlineKeyboardButton(text="Next ›", callback_data=f"{prefix}:{page + 1}"))
    rows = [navigation] if navigation else []
    rows.append([InlineKeyboardButton(text="← Back", callback_data=back)])
    return InlineKeyboardMarkup(inline_keyboard=rows)
