const captions = {
  editor: ["드뷔시 · 달빛　/　시연용 선곡", "드뷔시의 〈달빛〉을 선택한 태그 편집기"],
  download: ["클래식 선곡 · 15곡 중 7곡 저장 (시연)", "M4A 챕터 분할 중 7/15곡 저장, 전체 진행률 46%"],
  settings: ["설정　/　기기 프로필과 음반 검색", "현재 선택한 기기 프로필과 음반 검색 설정"]
};
const buttons = document.querySelectorAll("[data-view]");
for (const button of buttons) {
  button.addEventListener("click", () => {
    const view = button.dataset.view;
    const path = "assets/" + view + ".png";
    const image = document.getElementById("app-screen");
    image.src = path;
    image.alt = captions[view][1];
    document.getElementById("caption").textContent = captions[view][0];
    for (const id of ["full-screen", "original"]) document.getElementById(id).href = path;
    for (const item of buttons) item.setAttribute("aria-pressed", String(item === button));
  });
}
