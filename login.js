function slideTo(page) {
  const panel = document.getElementById("darkPanel");
  if (page === "register") {
    panel.classList.add("slide-right");
  } else {
    panel.classList.remove("slide-right");
  }
}

async function handleLogin() {
  const email = document.getElementById("loginEmail").value.trim();
  const password = document.getElementById("loginPassword").value;
  const error = document.getElementById("loginError");

  if (email === "" || password === "") {
    error.textContent = "Please fill in all fields.";
    return;
  }

  const response = await fetch("/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password })
  });

  const data = await response.json();

  if (data.success) {
    window.location.href = "/home.html";
  } else {
    error.textContent = data.message;
    document.getElementById("loginPassword").value = "";
  }
}

async function handleRegister() {
  const email = document.getElementById("registerEmail").value.trim();
  const password = document.getElementById("registerPassword").value;
  const confirm = document.getElementById("confirmPassword").value;
  const error = document.getElementById("registerError");

  if (email === "" || password === "" || confirm === "") {
    error.textContent = "Please fill in all fields.";
    return;
  }

  const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  if (!emailPattern.test(email)) {
    error.textContent = "Please enter a valid email address.";
    return;
  }

  const response = await fetch("/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password, confirm })
  });

  const data = await response.json();

  if (data.success) {
    error.style.color = "green";
    error.textContent = data.message;
    setTimeout(() => {
      slideTo("login");
      error.textContent = "";
      error.style.color = "red";
    }, 1500);
  } else {
    error.textContent = data.message;
  }
}

function message() {
  alert("unlucky")
}