from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message


async def render(callback: CallbackQuery, text: str, keyboard: InlineKeyboardMarkup | None = None) -> None:
    if callback.message is None:
        return
    if callback.message.photo:
        if len(text) <= 1000:
            await callback.message.edit_caption(caption=text, parse_mode="HTML", reply_markup=keyboard)
            return
        await callback.message.delete()
        await answer_message(callback.message, text, keyboard)
        return
    chunks = [text[index : index + 3900] for index in range(0, len(text), 3900)] or [text]
    await callback.message.edit_text(chunks[0], parse_mode="HTML", reply_markup=keyboard)
    for chunk in chunks[1:]:
        await callback.message.answer(chunk, parse_mode="HTML")


async def answer_message(message: Message, text: str, keyboard: InlineKeyboardMarkup | None = None) -> None:
    chunks = [text[index : index + 3900] for index in range(0, len(text), 3900)] or [text]
    await message.answer(chunks[0], parse_mode="HTML", reply_markup=keyboard)
    for chunk in chunks[1:]:
        await message.answer(chunk, parse_mode="HTML")
