const DEEPSEEK_ENDPOINT = "/api/deepseek";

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
  skills: "",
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
  loadSkills();
}

function renderSkillList() {
  els.skillList.innerHTML = SKILL_FILES.map(
    (skill) => `<li><strong>${skill.title}</strong><br>${skill.path}<br>${skill.description}</li>`
  ).join("");
}

async function loadSkills() {
  try {
    const docs = await Promise.all(
      SKILL_FILES.map(async (skill) => {
        const response = await fetch(skill.path);
        if (!response.ok) throw new Error(`${skill.path} 读取失败`);
        return `# ${skill.title}\n${await response.text()}`;
      })
    );
    state.skills = docs.join("\n\n---\n\n");
    setStatus("Skills 文档已载入，可以开始。");
  } catch (error) {
    state.skills = "";
    setStatus("未能自动载入 skills 文档。请用本地服务器打开网页。", true);
  }
}

async function startGame() {
  if (!state.apiKey) {
    setStatus("请先输入 DeepSeek API Key。", true);
    els.apiKey.focus();
    return;
  }

  setBusy(true, "正在穿越到随机世界...");
  resetStoryArea();

  const prompt = {
    mode: "start",
    openingTone: els.openingTone.value,
    stats: state.stats
  };

  try {
    const data = await askModel(prompt);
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

  const prompt = {
    mode: "next_year",
    selectedChoice: choice,
    age: state.age,
    world: state.world,
    title: state.title,
    summary: state.summary,
    stats: state.stats
  };

  try {
    const data = await askModel(prompt);
    applyModelResult(data);
    setStatus(data.hasEvent ? "今年出现了需要选择的事件。" : "这一年没有大事件，但命运仍在改变。");
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    setBusy(false);
  }
}

async function askModel(payload) {
  const response = await fetch(DEEPSEEK_ENDPOINT, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "x-deepseek-key": state.apiKey
    },
    body: JSON.stringify({
      model: state.model,
      temperature: 1.05,
      response_format: { type: "json_object" },
      messages: [
        {
          role: "system",
          content: buildSystemPrompt()
        },
        {
          role: "user",
          content: JSON.stringify(payload, null, 2)
        }
      ]
    })
  });

  if (!response.ok) {
    const text = await response.text();
    throw new Error(`DeepSeek 请求失败：${response.status} ${text.slice(0, 180)}`);
  }

  const data = await response.json();
  const content = data.choices?.[0]?.message?.content;
  if (!content) throw new Error("模型没有返回故事内容。");

  try {
    return JSON.parse(content);
  } catch (error) {
    throw new Error("模型返回的不是合法 JSON。可以在 skills 文档里继续强化输出格式。");
  }
}

function buildSystemPrompt() {
  return `
你是一个大模型驱动的人生模拟器游戏引擎。你必须主要依赖临场生成，不要使用固定剧本。

你会收到两种 mode：
1. start：生成开局穿越世界、角色初始处境、0 岁或初始年龄的第一段纪事。
2. next_year：年龄推进一年，生成这一年的纪事。不是每年都有事件，hasEvent 应该有明显随机性，建议约 35% 到 50% 年份有可选择事件。

必须只输出 JSON，不要输出 Markdown。JSON 格式：
{
  "age": 数字,
  "world": "世界名或世界标签",
  "title": "本段标题",
  "chronicle": "本年纪事，中文，180-380字，故事性强",
  "summary": "压缩到120字以内的长期状态摘要，供下一轮继续",
  "hasEvent": 布尔值,
  "choices": [
    { "id": "A", "text": "选项文本，20字以内" },
    { "id": "B", "text": "选项文本，20字以内" }
  ]
}

规则：
- 开局必须随机穿越到一个世界，可以是玄幻、科幻、恐怖、悬疑、现实异变或混合类型。
- 故事要吸引人，有画面、有伏笔、有后果，但不要替玩家做过多重大选择。
- 年度纪事每年都要输出；可选择事件不是每年都有。
- choices 只有 hasEvent 为 true 时才给 2 到 4 个；hasEvent 为 false 时 choices 为空数组。
- 尊重玩家初始数值：颜值、智商、家境、运气会影响处境和机会，但不要简单机械加减分。
- 如果 user 传入 selectedChoice，要让选择产生具体后果。

下面是可由开发者调整的 skills 文档，请优先遵守：
${state.skills || "暂无 skills 文档，按默认规则运行。"}
`;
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
