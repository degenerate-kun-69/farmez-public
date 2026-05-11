function toggleCropPicker() {

  document
    .getElementById("crop-overlay")
    .classList.toggle("show");
}

function selectCrop(value, label) {

  document.getElementById("reg-crop").value = value;

  document.getElementById(
    "selected-crop-text"
  ).innerText = label;

  document
    .getElementById("crop-overlay")
    .classList.remove("show");
}

// close when clicking outside
document.addEventListener("click", function (e) {

  const overlay = document.getElementById("crop-overlay");
  const grid = document.querySelector(".crop-picker-grid");
  const btn = document.getElementById("crop-picker-btn");

  if (
    overlay &&
    overlay.classList.contains("show") &&
    grid &&
    !grid.contains(e.target) &&
    !btn.contains(e.target)
  ) {
    overlay.classList.remove("show");
  }
});


/* =========================================================
   SOIL PICKER
========================================================= */

function toggleSoilPicker() {

  document
    .getElementById("soil-overlay")
    .classList.toggle("show");
}

function selectSoil(value, label) {

  document.getElementById("reg-soil").value = value;

  document.getElementById(
    "selected-soil-text"
  ).innerText = label;

  document
    .getElementById("soil-overlay")
    .classList.remove("show");
}

/* close outside */

document.addEventListener("click", function (e) {

  const overlay = document.getElementById("soil-overlay");
  const grid = overlay?.querySelector(".crop-picker-grid");
  const btn = document.getElementById("soil-picker-btn");

  if (
    overlay &&
    overlay.classList.contains("show") &&
    grid &&
    !grid.contains(e.target) &&
    !btn.contains(e.target)
  ) {
    overlay.classList.remove("show");
  }
});