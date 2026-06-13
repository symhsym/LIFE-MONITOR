const GAME_ENDPOINT = "/api/game";

const SKILL_FILES = [
  {
    title: "世界观生成",
    path: "./skills/worldbuilding.md",
    description: "控制开局穿越世界、时代背景和核心异常。"
  },
  {
    title: "年度纪事",
    path: "./skills/yearly_chronicle.md",
    description: "控制每一年故事的节奏、笔法和事件密度。"
  },
  {
    title: "事件选择",
    path: "./skills/event_choices.md",
    description: "控制随机事件、玩家选项和后果。"
  },
  {
    title: "类型色彩",
    path: "./skills/genre_palette.md",
    description: "控制玄幻、科幻、恐怖、悬疑的混合方式。"
  }
];

const state = {
  apiKey: localStorage.getItem("deepseek_api_key") || "",
  model: localStorage.getItem("deepseek_model") || "deepseek-chat",
  age: 0,
  world: "",
  title: "",
  summary: "",
  lastChoices: [],
  stats: {
    appearance: 6,
    intelligence: 6,
    family: 5,
    luck: 5
  }
};

const els = {
  apiKey: document.querySelector("#apiKey"),
  modelName: document.querySelector("#modelName"),
  openingTone: document.querySelector("#openingTone"),
  startGame: document.querySelector("#startGame"),
  nextYear: document.querySelector("#nextYear"),
  resetGame: document.querySelector("#resetGame"),
  ageValue: document.querySelector("#ageValue"),
  worldTag: document.querySelector("#worldTag"),
  storyTitle: document.querySelector("#storyTitle"),
  statusBar: document.querySelector("#statusBar"),
  chronicle: document.querySelector("#chronicle"),
  choiceBox: document.querySelector("#choiceBox"),
  choices: document.querySelector("#choices"),
  skillList: document.querySelector("#skillList")
};

const statInputs = [...document.querySelectorAll(".stat-row input")];

function init() {
  els.apiKey.value = state.apiKey;
  els.modelName.value = state.model;

  statInputs.forEach((input) => {
    input.addEventListener("input", () => {
      state.stats[input.id] = Number(input.value);
      input.nextElementSibling.value = input.value;
    });
  });

  els.apiKey.addEventListener("input", () => {
    state.apiKey = els.apiKey.value.trim();
    localStorage.setItem("deepseek_api_key", state.apiKey);
  });

  els.modelName.addEventListener("change", () => {
    state.model = els.modelName.value;
    localStorage.setItem("deepseek_model", state.model);
  });

  els.startGame.addEventListener("click", startGame);
  els.nextYear.addEventListener("click", () => advanceYear());
  els.resetGame.addEventListener("click", resetGame);

  renderSkillList();
  setStatus("Python 调度服务已就绪后，可以开始。");
}

function renderSkillList() {
  els.skillList.innerHTML = SKILL_FILES.map(
    (skill) => `<li><strong>${skill.title}</strong><br>${skill.path}<br>${skill.description}</li>`
  ).join("");
}

async function startGame() {
  if (!state.apiKey) {
    setStatus("请先输入 DeepSeek API Key。", true);
    els.apiKey.focus();
    return;
  }

  setBusy(true, "正在穿越到随机世界...");
  resetStoryArea();

  const payload = {
    mode: "start",
    openingTone: els.openingTone.value,
    stats: state.stats
  };

  try {
    const data = await askModel(payload);
    applyModelResult(data);
    els.nextYear.disabled = false;
    setStatus("开局完成。你可以继续进入下一年。");
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    setBusy(false);
  }
}

async function advanceYear(choice = null) {
  if (!state.apiKey) {
    setStatus("请先输入 DeepSeek API Key。", true);
    return;
  }

  setBusy(true, choice ? "正在推演选择的后果..." : "正在推演下一年...");
  hideChoices();

  const payload = {
    mode: "next_year",
    selectedChoice: choice,
    age: state.age,
    world: state.world,
    title: state.title,
    summary: state.summary,
    stats: state.stats
  };

  try {
    const data = await askModel(payload);
    applyModelResult(data);
    setStatus(data.hasEvent ? "今年出现了需要选择的事件。" : "这一年没有大事件，但命运仍在改变。");
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    setBusy(false);
  }
}

async function askModel(payload) {
  const response = await fetch(GAME_ENDPOINT, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "x-deepseek-key": state.apiKey
    },
    body: JSON.stringify({
      model: state.model,
      payload
    })
  });

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(data?.error || `请求失败：${response.status}`);
  }

  return data;
}

function applyModelResult(data) {
  state.age = Number.isFinite(Number(data.age)) ? Number(data.age) : state.age + 1;
  state.world = data.world || state.world || "未知世界";
  state.title = data.title || "无题纪事";
  state.summary = data.summary || state.summary;
  state.lastChoices = Array.isArray(data.choices) ? data.choices : [];

  els.ageValue.textContent = state.age;
  els.worldTag.textContent = state.world;
  els.storyTitle.textContent = state.title;
  appendEntry(state.age, state.title, data.chronicle || "这一年悄然过去，命运暂时没有留下清晰的文字。");

  if (data.hasEvent && state.lastChoices.length) {
    showChoices(state.lastChoices);
  } else {
    hideChoices();
  }
}

function appendEntry(age, title, text) {
  const entry = document.createElement("section");
  entry.className = "entry";
  entry.innerHTML = `<h3>${age} 岁 · ${escapeHtml(title)}</h3><p>${escapeHtml(text)}</p>`;
  els.chronicle.appendChild(entry);
  entry.scrollIntoView({ behavior: "smooth", block: "end" });
}

function showChoices(choices) {
  els.choiceBox.classList.remove("hidden");
  els.choices.innerHTML = "";
  choices.forEach((choice) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "choice-button";
    button.textContent = `${choice.id || ""}. ${choice.text || "继续观察"}`;
    button.addEventListener("click", () => advanceYear(choice));
    els.choices.appendChild(button);
  });
}

function hideChoices() {
  els.choiceBox.classList.add("hidden");
  els.choices.innerHTML = "";
}

function resetStoryArea() {
  state.age = 0;
  state.world = "";
  state.title = "";
  state.summary = "";
  state.lastChoices = [];
  els.ageValue.textContent = "0";
  els.worldTag.textContent = "正在穿越";
  els.storyTitle.textContent = "命运载入中";
  els.chronicle.innerHTML = "";
  hideChoices();
}

function resetGame() {
  resetStoryArea();
  els.worldTag.textContent = "等待穿越";
  els.storyTitle.textContent = "输入 API Key 后开始";
  els.chronicle.innerHTML = "<p>这里会显示每一年的纪事。开局会随机穿越到一个世界，之后不是每年都有大事件，但每一年都会有一段故事沉淀下来。</p>";
  els.nextYear.disabled = true;
  setStatus("已重开。");
}

function setBusy(isBusy, message = "") {
  els.startGame.disabled = isBusy;
  els.nextYear.disabled = isBusy || (!state.world && state.age === 0);
  if (message) setStatus(message);
}

function setStatus(message, isError = false) {
  els.statusBar.textContent = message;
  els.statusBar.classList.toggle("error", isError);
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

init();
