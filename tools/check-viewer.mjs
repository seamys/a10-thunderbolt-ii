// Browser checks shared by the desktop and narrow-viewport captures.
export async function checkExhibit({ evaluate, until, capture }) {
  const check = async (expression, message) => {
    if (!await evaluate(expression)) throw new Error(message);
  };
  const click = selector => evaluate("document.querySelector(" + JSON.stringify(selector) + ").click()");
  const select = (id, value) => evaluate(
    "(() => { const el = document.getElementById(" + JSON.stringify(id) + "); el.value = " +
    JSON.stringify(value) + "; el.dispatchEvent(new Event('change', {bubbles:true})); })()"
  );
  await evaluate("document.querySelector('#viewer-app').scrollIntoView({behavior:'instant',block:'center'})");
  await until("document.querySelector('#viewer-app')?.dataset.state === 'ready'", "Viewer failed to decode the GLB");
  await check("document.querySelector('#viewer-app canvas').width > 0", "Empty viewer canvas");
  await check("document.documentElement.scrollWidth <= innerWidth + 1", "Horizontal layout overflow");
  await select("v-preset", "below");
  await click("#v-stores");
  await check("document.querySelector('#v-stores').getAttribute('aria-pressed') === 'false'", "Display stores remained visible");
  await click("#v-stores");
  await select("v-engine", "idle");
  await until("parseFloat(document.querySelector('#v-n1').textContent) > 0", "Fan speed did not rise");
  await click("[data-language='zh']");
  await check("document.documentElement.lang.startsWith('zh') && /[\u3400-\u9fff]/.test(document.title)", "Chinese language selection failed");
  await capture("zh_below");
  await click("#v-reset");

  await click("#drawing [data-lb]");
  await until("document.querySelector('#lb[open] img').naturalWidth > 1000", "Full drawing did not open");
  await click("#lb-plus");
  await check("Number(document.querySelector('#lb-sheet').dataset.scale) > 1", "Lightbox zoom failed");
  await click("#lb-close");
  await click("#exhibits [data-lb]");
  await until("document.querySelector('#lb[open] img').naturalWidth === 2400", "Full display photograph did not open");
  await capture("zh_plate");
  await click("#lb-close");
  await check("localStorage.getItem('a10.lang') === 'zh'", "Language preference was not retained");
  await click("[data-language='en']");
  await check("document.documentElement.lang === 'en'", "Return to English failed");
  console.log("3D model, underside, display stores, engine, languages, drawing and full-size plates passed");
}
