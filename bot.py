# bot.py
import os
import json
import discord
from discord.ext import commands
from discord import app_commands

# ========================================
# JSON 데이터 로딩
# ========================================
DATA_FILE = "data_items.json"

def load_data():
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    items = data.get("items", {})
    npc_prices = data.get("npc_prices", {})
    return items, npc_prices

ITEMS, NPC_PRICES = load_data()

# ========================================
# 디스코드 기본 설정
# ========================================
intents = discord.Intents.default()
intents.message_content = True

# prefix는 슬래시명령에 직접 영향은 없지만 Bot 생성에 필요해서 둠
bot = commands.Bot(command_prefix="!", intents=intents)

# 길드별 거래소 가격 저장
MARKET_PRICES: dict[int, dict[str, int]] = {}


# ========================================
# 원가 계산 유틸 함수
# ========================================
def calc_cost_for_guild(guild_id: int, item_name: str):
    data = ITEMS.get(item_name)
    if not data:
        return None, ["아이템을 찾을 수 없어"], []

    guild_prices = MARKET_PRICES.get(guild_id, {})

    total_cost = 0
    unknown_market: list[str] = []
    breakdown: list[dict] = []

    for ing in data["ingredients"]:
        name = ing["name"]
        qty = ing["qty"]

        if name in NPC_PRICES:
            unit_price = NPC_PRICES[name]
        else:
            unit_price = guild_prices.get(name)
            if unit_price is None:
                unknown_market.append(name)
                continue

        ing_total = unit_price * qty
        total_cost += ing_total

        breakdown.append({
            "name": name,
            "qty": qty,
            "unit": unit_price,
            "total": ing_total,
        })

    return total_cost, unknown_market, breakdown


# ========================================
# READY + 슬래시 커맨드 동기화
# ========================================
@bot.event
async def on_ready():
    try:
        await bot.tree.sync()
        print("슬래시 명령어 동기화 완료!")
    except Exception as e:
        print("슬래시 명령어 동기화 중 오류:", e)

    print(f"로그인됨: {bot.user} (id: {bot.user.id})")
    print("====== SLASH BOT STARTED ======")


# ========================================
# /레시피
# ========================================
@bot.tree.command(name="레시피", description="아이템의 제작 레시피를 보여줍니다.")
@app_commands.describe(item_name="레시피를 보고 싶은 아이템 이름")
async def slash_recipe(interaction: discord.Interaction, item_name: str):
    data = ITEMS.get(item_name)
    if not data:
        await interaction.response.send_message(
            "그런 아이템은 없는데.. 아이템 이름을 다시 확인해줘!",
            ephemeral=True
        )
        return

    category = data["category"]
    output_qty = data.get("output_qty", 1)

    if output_qty > 1:
        result_text = f"{item_name} {output_qty}개"
    else:
        result_text = f"{item_name} 1개"

    ing_lines = []
    for ing in data["ingredients"]:
        name = ing["name"]
        qty = ing["qty"]

        if name in NPC_PRICES:
            ing_lines.append(f"- {name} {qty}개 🏪 *상점 재료*")
        else:
            ing_lines.append(f"- {name} {qty}개")

    ingredients_text = "\n".join(ing_lines)

    description = (
        f"🍳 **결과물**\n"
        f"→ {result_text}\n\n"
        f"🧺 **재료 목록**\n"
        f"{ingredients_text}\n\n"
        f"💡 **TIP**\n"
        f"상점 재료(🏪) 외 거래소 재료는 `/가격` 으로 먼저 등록해 주세요!"
    )

    embed = discord.Embed(
        title=f"🌸 [{category}] {item_name} 레시피",
        description=description,
        color=discord.Color.orange(),
    )
    await interaction.response.send_message(embed=embed)


# ========================================
# /가격
# ========================================
@bot.tree.command(name="가격", description="거래소 재료의 가격을 등록합니다.")
@app_commands.describe(
    material_name="재료 이름",
    price="1개당 가격 (키나)"
)
async def slash_price(
    interaction: discord.Interaction,
    material_name: str,
    price: int
):
    guild = interaction.guild
    if guild is None:
        await interaction.response.send_message(
            "이 명령어는 서버에서만 사용할 수 있어요!",
            ephemeral=True
        )
        return

    guild_id = guild.id
    MARKET_PRICES.setdefault(guild_id, {})
    MARKET_PRICES[guild_id][material_name] = price

    await interaction.response.send_message(
        f"💰 `{material_name}` 1개 당 가격을 **{price:,} 키나**로 설정하였습니다!"
    )


# ========================================
# /원가
# ========================================
@bot.tree.command(name="원가", description="해당 아이템의 제작 원가를 계산합니다.")
@app_commands.describe(item_name="원가를 계산할 아이템 이름")
async def slash_cost(interaction: discord.Interaction, item_name: str):
    guild = interaction.guild
    if guild is None:
        await interaction.response.send_message(
            "이 명령어는 서버에서만 사용할 수 있어요!",
            ephemeral=True
        )
        return

    guild_id = guild.id

    if item_name not in ITEMS:
        await interaction.response.send_message(
            "그런 아이템은 없는데.. 아이템 이름을 다시 확인해줘!",
            ephemeral=True
        )
        return

    total, unknown_market, breakdown = calc_cost_for_guild(guild_id, item_name)
    data = ITEMS[item_name]
    category = data.get("category", "원가 계산")
    output_qty = data.get("output_qty", 1)

    # 가격 미설정 시
    if unknown_market:
        missing_list = "\n".join(f"- {name} 1개" for name in unknown_market)

        description = (
            "아직 **가격이 설정되지 않은 재료**가 있어요!\n\n"
            "📦 **가격이 필요한 재료 목록**\n"
            f"{missing_list}\n\n"
            "💬 `/가격 재료이름 가격` 으로 각각 입력해주세요!\n\n"
            "📌 **예시**\n"
            "```txt\n/가격 싱싱한 생고기 6000\n/가격 쿠쿠르 3000\n```"
        )

        embed = discord.Embed(
            title="⚠ 가격 정보 부족",
            description=description,
            color=discord.Color.orange(),
        )
        await interaction.response.send_message(embed=embed)
        return

    # 정상 계산 시
    max_name_len = max(len(ing["name"]) for ing in breakdown)
    name_col_width = max_name_len + 2

    detail_lines = []
    for ing in breakdown:
        name_padded = ing["name"].ljust(name_col_width)
        qty_str = str(ing["qty"]).rjust(2)
        total_str = f"{ing['total']:,}".rjust(10)
        detail_lines.append(f"{name_padded} × {qty_str} = {total_str}")

    breakdown_text = "```txt\n" + "\n".join(detail_lines) + "\n```"

    if output_qty > 1:
        result_text = f"{item_name} {output_qty}개"
    else:
        result_text = f"{item_name} 1개"

    description = (
        f"📦 **대상 제작물**\n"
        f"→ {result_text}\n\n"
        f"📊 **재료별 비용**\n"
        f"{breakdown_text}\n"
        f"💛 **최종 비용: {total:,} 키나 💛**"
    )

    embed = discord.Embed(
        title=f"💰 [{category}] {item_name} 원가 계산",
        description=description,
        color=discord.Color.orange(),
    )
    await interaction.response.send_message(embed=embed)


# ========================================
# /도움말
# ========================================
@bot.tree.command(name="도움말", description="봇 사용법을 간단히 안내합니다.")
async def slash_help(interaction: discord.Interaction):
    embed = discord.Embed(
        title="📘 아이온2 제작도우미 봇 – 사용법 안내",
        description="가장 중요한 3개의 명령어만 기억하면 됩니다!",
        color=discord.Color.orange()
    )

    embed.add_field(
        name="🌸 1) 레시피 확인",
        value=(
            "**`/레시피 아이템명`**\n"
            "해당 아이템의 **제작 재료 / 상점 재료 / 결과물 수량**을 보여줍니다.\n"
            "예) `/레시피 달인의 쿠쿠르 고기 튀김`"
        ),
        inline=False
    )

    embed.add_field(
        name="💰 2) 재료 가격 등록",
        value=(
            "**`/가격 재료이름 가격`**\n"
            "거래소에서 구매하는 재료는 **가격 등록이 필요해요**.\n"
            "예) `/가격 싱싱한 생고기 6000`"
        ),
        inline=False
    )

    embed.add_field(
        name="📦 3) 원가 계산",
        value=(
            "**`/원가 아이템명`**\n"
            "재료별 단가 × 수량 계산 후 **최종 제작 비용**을 보여줍니다.\n"
            "예) `/원가 달인의 쿠쿠르 고기 튀김`"
        ),
        inline=False
    )

    embed.add_field(
        name="🏪 상점 재료는?",
        value="상점 재료는 **가격 등록 필요 없음!** 자동으로 적용돼요.",
        inline=False
    )

    embed.set_footer(text="아이온2 제작도우미 봇 💛  |  /레시피 /가격 /원가 /도움말")

    await interaction.response.send_message(embed=embed, ephemeral=True)


# ========================================
# 실행 (환경변수에서 토큰 읽기)
# ========================================
if __name__ == "__main__":
    token = os.getenv("DISCORD_BOT_TOKEN")
    if not token:
        print("DISCORD_BOT_TOKEN 환경변수가 설정되지 않았어요!")
    else:
        bot.run(token)
