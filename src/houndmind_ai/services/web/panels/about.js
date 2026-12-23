// About: what this build is, and the licence it ships under.
//
// Both facts come from `/meta` (`version`, `license`), fetched once at boot into `store.meta`,
// so the panel cannot drift from the release or carry a second copy of the version.

export const about = {
  id: "about",
  label: "About",

  mount(root) {
    root.innerHTML = `
      <div class="card">
        <h3>About HoundMind</h3>
        <p class="hint">A modular AI framework for the SunFounder PiDog, driven from this console
        or the REST and WebSocket API.</p>
        <table>
          <thead><tr><th>Fact</th><th>Value</th></tr></thead>
          <tbody>
            <tr><td>Version</td><td class="mono" id="ab-version">-</td></tr>
            <tr><td>Licence</td><td class="mono" id="ab-license">-</td></tr>
          </tbody>
        </table>
        <p class="hint">The version matches <span class="mono">pyproject.toml</span> and the release
        in <span class="mono">CHANGELOG.md</span>; the licence is GPL-3.0.</p>
      </div>`;

    const version = root.querySelector("#ab-version");
    const license = root.querySelector("#ab-license");

    return {
      update(source) {
        const meta = (source && source.meta) || {};
        version.textContent = meta.version || "unknown";
        license.textContent = meta.license || "unknown";
      },
    };
  },
};
