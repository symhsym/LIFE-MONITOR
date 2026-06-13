const GAME_ENDPOINT = "/api/game";
const DEFAULT_STATS = {
  appearance: 0,
  intelligence: 0,
  family: 0,
  luck: 0,
  constitution: 0,
  happiness: 0
};

const state = {
  demoCode: localStorage.getItem("life_demo_code") || "",
  clientId: localStorage.getItem("life_demo_client_id") || createClientId(),
  gender: "随机",
  age: 0,
  world: "",
  worldDirection: "",
  title: "",
  summary: "",
  history: [],
  pendingChoice: null,
  lastChoices: [],
  ruleState: null,
  maxAge: 100,
  isGeneratingBirth: false,
  stats: { ...DEFAULT_STATS }
};

const els = {
  setupView: document.querySelector("#setupView"),
  gameView: document.querySelector("#gameView"),
  demoCode: document.querySelector("#demoCode"),
  gender: document.querySelector("#gender"),
  generateWorld: document.querySelector("#generateWorld"),
  nextYear: document.querySelector("#nextYear"),
  resetFromGame: document.querySelector("#resetFromGame"),
  setupStatus: document.querySelector("#setupStatus"),
  pointBudget: document.querySelector("#pointBudget"),
  presetGender: document.querySelector("#presetGender"),
  presetAppearance: document.querySelector("#presetAppearance"),
  presetIntelligence: document.querySelector("#presetIntelligence"),
  presetFamily: document.querySelector("#presetFamily"),
  presetLuck: document.querySelector("#presetLuck"),
  presetConstitution: document.querySelector("#presetConstitution"),
  presetHappiness: document.querySelector("#presetHappiness"),
  currentAge: document.querySelector("#currentAge"),
  currentTitle: document.querySelector("#currentTitle"),
  currentChronicle: document.querySelector("#currentChronicle"),
  statusBar: document.querySelector("#statusBar"),
  choiceBox: document.querySelector("#choiceBox"),
  choices: document.querySelector("#choices")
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
  els.gender.value = state.gender;

  statInputs.forEach((input) => {
    input.addEventListener("input", () => {
      syncStatInput(input);
      updatePointBudget();
      renderPresetPanel();
    });
    syncStatInput(input);
  });

  updatePointBudget();

  els.demoCode.addEventListener("input", () => {
    state.demoCode = els.demoCode.value.trim();
    localStorage.setItem("life_demo_code", state.demoCode);
  });
  els.gender.addEventListener("change", () => {
    state.gender = els.gender.value;
    renderPresetPanel();
  });

  els.generateWorld.addEventListener("click", generateWorld);
  els.nextYear.addEventListener("click", () => advanceYear());
  els.resetFromGame.addEventListener("click", resetGame);
}

function syncStatInput(input) {
  state.stats[input.id] = Number(input.value);
  input.nextElementSibling.value = input.value;
}

function updatePointBudget() {
  const used = getStatTotal();
  els.pointBudget.textContent = `已分配点数：${used}`;
  els.pointBudget.classList.toggle("is-complete", used > 0);
}

function getStatTotal() {
  return Object.values(state.stats).reduce((sum, value) => sum + Number(value || 0), 0);
}

function applyStats(nextStats) {
  const keys = Object.keys(state.stats);
  keys.forEach((key) => {
    const value = Number(nextStats?.[key]);
    if (Number.isFinite(value)) {
      state.stats[key] = Math.max(0, Math.min(10, Math.round(value)));
      const input = document.querySelector(`#${key}`);
      if (input) {
        input.value = String(state.stats[key]);
        input.nextElementSibling.value = input.value;
      }
    }
  });
  updatePointBudget();
  renderPresetPanel();
}

async function generateWorld() {
  if (!state.demoCode) {
    setSetupStatus("请先输入体验码。", true);
    els.demoCode.focus();
    return;
  }
  setBusy(true, "正在生成出生背景...");
  setSetupStatus("正在生成出生背景...");
  const selectedGender = state.gender;
  resetSimulationState();
  state.gender = selectedGender;
  els.gender.value = selectedGender;
  state.isGeneratingBirth = true;

  const payload = {
    mode: "create_world",
    gender: state.gender,
    stats: state.stats,
    history: []
  };

  try {
    els.setupView.classList.add("hidden");
    els.gameView.classList.remove("hidden");
    els.currentAge.textContent = "0";
    els.currentTitle.textContent = "出生中";
    els.currentChronicle.classList.add("birth-loading");
    els.currentChronicle.textContent = "在医院出生中...";
    els.statusBar.classList.add("hidden");
    updateNextButtonMode();

    const data = await askModel(payload);
    applyWorldResult(data);
    els.statusBar.classList.remove("hidden");
    setStatus("出生背景已生成。点击“开始”进入人生。");
  } catch (error) {
    state.isGeneratingBirth = false;
    els.setupView.classList.remove("hidden");
    els.gameView.classList.add("hidden");
    els.currentChronicle.classList.remove("birth-loading");
    els.statusBar.classList.remove("hidden");
    setSetupStatus(error.message, true);
  } finally {
    setBusy(false);
  }
}

async function advanceYear(choice = null) {
  setBusy(true, choice ? "正在推演选择的后果..." : "正在生成这一年的进展...");
  hideChoices();
  els.currentTitle.textContent = "生成中";
  els.currentChronicle.textContent = "";

  const payload = {
    mode: "next_year",
    selectedChoice: choice,
    age: state.age,
    maxAge: state.maxAge,
    gender: state.gender,
    world: state.world,
    worldDirection: state.worldDirection,
    title: state.title,
    summary: state.summary,
    history: state.history,
    ruleState: state.ruleState,
    stats: state.stats
  };

  try {
    const data = await askModel(payload);
    const hasEnded = applyYearResult(data);
    if (!hasEnded) {
      setStatus(data.hasEvent ? "今年出现了需要选择的事件。" : "这一年平稳过去。");
    }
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

  if (!response.ok) {
    const data = await response.json().catch(() => null);
    throw new Error(data?.error || `请求失败：${response.status}`);
  }

  const data = await response.json().catch(() => null);
  if (!data) {
    throw new Error("服务器返回格式异常，请重试。");
  }
  return data;
}

function applyWorldResult(data) {
  state.age = 0;
  state.world = data.world || "中国";
  state.gender = data.gender || state.gender;
  els.gender.value = state.gender === "男" || state.gender === "女" ? state.gender : "随机";
  state.worldDirection = data.worldDirection || data.chronicle || "这段人生将在真实的中国日常中展开。";
  state.title = data.title || "人生开始";
  state.summary = data.summary || state.worldDirection;
  applyStats(data.stats);
  state.history = [{
    age: 0,
    title: state.title,
    chronicle: state.worldDirection,
    summary: state.summary,
    selectedChoice: "",
    stats: { ...state.stats }
  }];
  state.pendingChoice = null;
  state.lastChoices = [];
  state.ruleState = data.ruleState || state.ruleState;
  state.maxAge = Number.isFinite(Number(data.maxAge)) ? Number(data.maxAge) : state.maxAge;
  state.isGeneratingBirth = false;

  renderPresetPanel();
  els.currentAge.textContent = "0";
  els.currentTitle.textContent = state.title;
  els.currentChronicle.classList.remove("birth-loading");
  els.currentChronicle.textContent = state.worldDirection;
  updateNextButtonMode();
  hideChoices();
}

function applyYearResult(data) {
  state.age = Number.isFinite(Number(data.age)) ? Number(data.age) : state.age + 1;
  state.world = data.world || state.world || "未知世界";
  state.gender = data.gender || state.gender;
  els.gender.value = state.gender === "男" || state.gender === "女" ? state.gender : "随机";
  state.worldDirection = data.worldDirection || state.worldDirection;
  state.title = data.title || "无题纪事";
  state.summary = data.summary || state.summary;
  state.lastChoices = Array.isArray(data.choices) ? data.choices : [];
  state.ruleState = data.ruleState || state.ruleState;
  applyStats(data.stats);
  appendHistory(data);
  state.pendingChoice = null;

  els.currentAge.textContent = state.age;
  els.currentTitle.textContent = state.title;
  els.currentChronicle.textContent = data.chronicle || "这一年悄然过去，命运暂时没有留下清晰的文字。";
  updateNextButtonMode();

  if (data.isAlive === false || state.age >= state.maxAge) {
    els.nextYear.disabled = true;
    hideChoices();
    setStatus(data.lifeEndReason || "这段人生已经走到终点。");
    return true;
  }

  if (data.hasEvent && state.lastChoices.length) {
    showChoices(state.lastChoices);
  } else {
    hideChoices();
  }
  return false;
}

function showChoices(choices) {
  els.choiceBox.classList.remove("hidden");
  els.choices.innerHTML = "";
  choices.forEach((choice) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "choice-button";
    button.textContent = `${choice.id || ""}. ${choice.text || "继续观察"}`;
    button.addEventListener("click", () => {
      state.pendingChoice = choice;
      advanceYear(choice);
    });
    els.choices.appendChild(button);
  });
}

function hideChoices() {
  els.choiceBox.classList.add("hidden");
  els.choices.innerHTML = "";
}

function appendHistory(data) {
  const selectedChoice = state.pendingChoice
    ? `${state.pendingChoice.id || ""}. ${state.pendingChoice.text || ""}`.trim()
    : "";
  state.history.push({
    age: Number.isFinite(Number(data.age)) ? Number(data.age) : state.age,
    title: data.title || state.title,
    chronicle: data.chronicle || data.worldDirection || "",
    summary: data.summary || state.summary || "",
    selectedChoice,
    stats: { ...state.stats }
  });
  if (state.history.length > 100) {
    state.history = state.history.slice(-100);
  }
}

function resetGame() {
  resetSimulationState();
  applyStats(DEFAULT_STATS);
  els.setupView.classList.remove("hidden");
  els.gameView.classList.add("hidden");
  setSetupStatus("准备开始新的人生。");
}

function resetSimulationState() {
  state.age = 0;
  state.gender = "随机";
  els.gender.value = "随机";
  state.world = "";
  state.worldDirection = "";
  state.title = "";
  state.summary = "";
  state.history = [];
  state.pendingChoice = null;
  state.lastChoices = [];
  state.ruleState = null;
  state.maxAge = 100;
  state.isGeneratingBirth = false;
  els.nextYear.disabled = false;
  els.currentChronicle.classList.remove("birth-loading");
  els.statusBar.classList.remove("hidden");
  updateNextButtonMode();
  hideChoices();
}

function renderPresetPanel() {
  els.presetGender.textContent = state.gender;
  els.presetAppearance.textContent = state.stats.appearance;
  els.presetIntelligence.textContent = state.stats.intelligence;
  els.presetFamily.textContent = state.stats.family;
  els.presetLuck.textContent = state.stats.luck;
  els.presetConstitution.textContent = state.stats.constitution;
  els.presetHappiness.textContent = state.stats.happiness;
}

function setBusy(isBusy, message = "") {
  els.generateWorld.disabled = isBusy;
  els.nextYear.disabled = isBusy || state.age >= state.maxAge;
  updateNextButtonMode();
  if (message && !els.gameView.classList.contains("hidden")) {
    setStatus(message);
  }
}

function updateNextButtonMode() {
  const isOpeningStart = state.age === 0 && state.worldDirection;
  els.nextYear.classList.toggle("hidden", state.isGeneratingBirth);
  els.nextYear.textContent = isOpeningStart ? "开始" : "进入下一年";
  els.nextYear.classList.toggle("start-button", Boolean(isOpeningStart));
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
