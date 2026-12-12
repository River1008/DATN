

const IrisMethod = (() => {
    const KEY = 'irisMethod';
    const NAMES = { cnn: 'CNN', iriscode: 'IrisCode' };
    let current = 'cnn';
    try { if (localStorage.getItem(KEY) === 'iriscode') current = 'iriscode'; } catch (e) {  }

    const host = document.getElementById('methodPicker');
    if (host) {
        const label = document.createElement('div');
        label.className = 'small text-secondary fw-semibold mb-1';
        label.textContent = 'Cách chấm mống mắt:';
        const group = document.createElement('div');
        group.className = 'btn-group';
        group.setAttribute('role', 'group');
        const draw = () => group.querySelectorAll('button').forEach(button => {
            const on = button.dataset.method === current;

            button.className = 'btn btn-sm ' + (on ? 'btn-primary fw-bold' : 'btn-light border text-secondary');
            button.textContent = (on ? '✓ ' : '') + NAMES[button.dataset.method];
            button.setAttribute('aria-pressed', String(on));
        });
        Object.keys(NAMES).forEach(method => {
            const button = document.createElement('button');
            button.type = 'button';
            button.dataset.method = method;
            button.addEventListener('click', () => {
                if (current === method) return;
                current = method;
                try { localStorage.setItem(KEY, method); } catch (e) {  }
                draw();
                host.dispatchEvent(new CustomEvent('methodchange'));
            });
            group.append(button);
        });
        draw();
        host.append(label, group);
    }

    const force = method => { current = method; if (host) host.replaceChildren(Object.assign(document.createElement('div'),
        { className: 'small text-secondary', textContent: 'Chấm mống mắt bằng ' + NAMES[method] })); };
    return { value: () => current, label: () => NAMES[current], force };
})();
