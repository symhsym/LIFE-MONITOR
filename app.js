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
  demoCode: localStorage.getItem("life_demo_code") || "",
  clientId: localStorage.getItem("life_demo_client_id") || createClientId(),
  age: 0,
  world: "",
  worldDirection: "",
  title: "",
  summary: "",
  lastChoices: [],
  maxAge: 100,
  stats: {
    appearance: 6,
    intelligence: 6,
    family: 5,
    luck: 5
  }
};

const els = {
  setupView: document.querySelector("#setupView"),
  gameView: document.querySelector("#gameView"),
  demoCode: document.querySelector("#demoCode"),
  openingTone: document.querySelector("#openingTone"),
  generateWorld: document.querySelector("#generateWorld"),
  nextYear: document.querySelector("#nextYear"),
  resetGame: document.querySelector("#resetGame"),
  resetFromGame: document.querySelector("#resetFromGame"),
  setupStatus: document.querySelector("#setupStatus"),
  worldName: document.querySelector("#worldName"),
  worldDirection: document.querySelector("#worldDirection"),
  currentAge: document.querySelector("#currentAge"),
  currentTitle: document.querySelector("#currentTitle"),
  currentChronicle: document.querySelector("#currentChronicle"),
  statusBar: document.querySelector("#statusBar"),
  choiceBox: document.querySelector("#choiceBox"),
  choices: document.querySelector("#choices"),
  skillList: document.querySelector("#skillList")
};

const statInputs = [...document.querySelectorAll(".stat-row input")];

function createClientId() {
  if (window.crypto?.randomUUID) {
    return window.crypto.randomUUID();
  }
  return `client-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function init() {
  localStorage.setItem("life_demo_client_id", state.clientId);
  els.demoCode.value = state.demoCode;

  statInputs.forEach((input) => {
    input.addEventListener("input", () => {
      state.stats[input.id] = Number(input.value);
      input.nextElementSibling.value = input.value;
    });
  });

  els.demoCode.addEventListener("input", () => {
    state.demoCode = els.demoCode.value.trim();
    localStorage.setItem("life_demo_code", state.demoCode);
  });

  els.generateWorld.addEventListener("click", generateWorld);
  els.nextYear.addEventListener("click", () => advanceYear());
  els.resetGame.addEventListener("click", resetGame);
  els.resetFromGame.addEventListener("click", resetGame);

  renderSkillList();
}

function renderSkillList() {
  els.skillList.innerHTML = SKILL_FILES.map(
    (skill) => `<li><strong>${skill.title}</strong><br>${skill.path}<br>${skill.description}</li>`
  ).join("");
}

async function generateWorld() {
  if (!state.demoCode) {
    setSetupStatus("请先输入体验码。", true);
    els.demoCode.focus();
    return;
  }

  setBusy(true, "正在生成世界观...");
  setSetupStatus("正在生成世界观...");
  resetSimulationState();

  const payload = {
    mode: "create_world",
    openingTone: els.openingTone.value,
    stats: state.stats
  };

  try {
    const data = await askModel(payload);
    applyWorldResult(data);
    els.setupView.classList.add("hidden");
    els.gameView.classList.remove("hidden");
    setStatus("世界已生成。点击“生成下一年”开始推进。");
  } catch (error) {
    setSetupStatus(error.message, true);
  } finally {
    setBusy(false);
  }
}

async function advanceYear(choice = null) {
  setBusy(true, choice ? "正在推演选择的后果..." : "正在生成这一年的进展...");
  hideChoices();

  const payload = {
    mode: "next_year",
    selectedChoice: choice,
    age: state.age,
    world: state.world,
    worldDirection: state.worldDirection,
    title: state.title,
    summary: state.summary,
    stats: state.stats
  };

  try {
    const data = await askModel(payload);
    applyYearResult(data);
    setStatus(data.hasEvent ? "今年出现了需要选择的事件。" : "这一年没有重大抉择，命运仍在缓慢推进。");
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
      "x-demo-code": state.demoCode,
      "x-client-id": state.clientId
    },
    body: JSON.stringify({
      payload
    })
  });

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(data?.error || `请求失败：${response.status}`);
  }

  return data;
}

function applyWorldResult(data) {
  state.age = 0;
  state.world = data.world || "未知世界";
  state.worldDirection = data.worldDirection || data.chronicle || "这个世界仍笼罩在未知之中。";
  state.title = data.title || "世界初成";
  state.summary = data.summary || state.worldDirection;
  state.lastChoices = [];

  els.worldName.textContent = state.world;
  els.worldDirection.textContent = state.worldDirection;
  els.currentAge.textContent = "0";
  els.currentTitle.textContent = "等待年度纪事";
  els.currentChronicle.textContent = "这里每次只显示当前这一年的进展，下一年生成后会替换旧内容。";
  hideChoices();
}

function applyYearResult(data) {
  state.age = Number.isFinite(Number(data.age)) ? Number(data.age) : state.age + 1;
  state.world = data.world || state.world || "未知世界";
  state.worldDirection = data.worldDirection || state.worldDirection;
  state.title = data.title || "无题纪事";
  state.summary = data.summary || state.summary;
  state.lastChoices = Array.isArray(data.choices) ? data.choices : [];

  els.worldName.textContent = state.world;
  els.currentAge.textContent = state.age;
  els.currentTitle.textContent = state.title;
  els.currentChronicle.textContent = data.chronicle || "这一年悄然过去，命运暂时没有留下清晰的文字。";

  if (state.age >= state.maxAge) {
    els.nextYear.disabled = true;
    setStatus(`这段人生已经抵达 ${state.maxAge} 岁，Demo 到此结束。`);
  }

  if (data.hasEvent && state.lastChoices.length) {
    showChoices(state.lastChoices);
  } else {
    hideChoices();
  }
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

function resetGame() {
  resetSimulationState();
  els.setupView.classList.remove("hidden");
  els.gameView.classList.add("hidden");
  setSetupStatus("准备生成你的世界。");
}

function resetSimulationState() {
  state.age = 0;
  state.world = "";
  state.worldDirection = "";
  state.title = "";
  state.summary = "";
  state.lastChoices = [];
  hideChoices();
}

function setBusy(isBusy, message = "") {
  els.generateWorld.disabled = isBusy;
  els.nextYear.disabled = isBusy || state.age >= state.maxAge;
  if (message && !els.gameView.classList.contains("hidden")) {
    setStatus(message);
  }
}

function setStatus(message, isError = false) {
  els.statusBar.textContent = message;
  els.statusBar.classList.toggle("error", isError);
}

function setSetupStatus(message, isError = false) {
  els.setupStatus.textContent = message;
  els.setupStatus.classList.toggle("error", isError);
}

init();
