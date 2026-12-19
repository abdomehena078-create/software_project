'use strict';
// Part 2 - question form: show only the fields that match the selected question type.
(() => {
  const qtype = document.querySelector('#qtype');
  if (qtype) {
    const refresh = () => document.querySelectorAll('[data-type]').forEach(el => {
      el.hidden = !el.dataset.type.split(' ').includes(qtype.value);
    });
    qtype.addEventListener('change', refresh); refresh();
  }
})();
