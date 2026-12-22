/**
 * crear_junta.js - Versión USDC (Stellar Soroban Testnet)
 * 1 USDC = 1 USD fijo.
 */

let organizerAddress = null;

function setConnectedWallet(address) {
    if (!address) return;
    organizerAddress = address.trim().toUpperCase();

    const walletDisplay = document.getElementById("walletAddress");
    if (walletDisplay) {
        walletDisplay.textContent = `${organizerAddress.slice(0, 6)}...${organizerAddress.slice(-4)}`;
        walletDisplay.classList.add("connected");
    }

    const btnCrear = document.getElementById("btnCrearJunta");
    if (btnCrear) {
        btnCrear.disabled = false;
    }
}

async function autoConnectWallet() {
    if (!window.StellarWallet) return;
    try {
        const addr = window.StellarWallet.getAddress();
        if (addr) {
            setConnectedWallet(addr);
        }
    } catch (err) {
        console.error("Error reconexión Stellar:", err);
    }
}

// 1. Cálculos dinámicos (USDC es 1:1 con USD)
function actualizarCalculos() {
    const numInput = document.getElementById("numero_participantes");
    const aporteInput = document.getElementById("cantidad_aporte");

    const num = parseInt(numInput.value || 0);
    const aporte = parseFloat(aporteInput.value || 0);

    const spanUSD = document.getElementById("aporteUSD");
    if (spanUSD && aporte > 0) {
        spanUSD.textContent = `$${aporte.toFixed(2)} USD`;
    }

    // Colateral en USDC: (Aporte * N) + 1%
    const spanColateral = document.getElementById("totalColateral");
    if (spanColateral) {
        if (num >= 3 && aporte > 0) {
            const total = (aporte * num) * 1.01;
            spanColateral.textContent = total.toFixed(2);
        } else {
            spanColateral.textContent = "0.00";
        }
    }
}

// 2. Init & Events
document.addEventListener("DOMContentLoaded", async () => {
    await autoConnectWallet();

    window.addEventListener("stellar:connected", (e) => {
        if (e.detail && e.detail.address) {
            setConnectedWallet(e.detail.address);
        }
    });

    const inputParticipantes = document.getElementById("numero_participantes");
    const inputAporte = document.getElementById("cantidad_aporte");
    const selectMes = document.getElementById("mes_ganador_organizador");
    const btnCrear = document.getElementById("btnCrearJunta");

    inputParticipantes.addEventListener("input", () => {
        const num = parseInt(inputParticipantes.value) || 3;
        selectMes.innerHTML = "";
        for (let i = 1; i <= num; i++) {
            const opt = document.createElement("option");
            opt.value = i;
            opt.textContent = `Mes ${i} ${i === 1 ? "🥇" : ""}`;
            selectMes.appendChild(opt);
        }
        actualizarCalculos();
    });

    inputAporte.addEventListener("input", actualizarCalculos);
    inputParticipantes.dispatchEvent(new Event("input"));

    // 3. Envío al Backend
    btnCrear.addEventListener("click", async () => {
        const resDiv = document.getElementById("resultado");

        if (!organizerAddress && window.StellarWallet) {
            try {
                const addr = await window.StellarWallet.connect();
                setConnectedWallet(addr);
            } catch (err) {
                alert(err.message || "Conecta tu wallet primero.");
                return;
            }
        }

        if (!organizerAddress) {
            alert("Conecta tu wallet primero.");
            return;
        }

        try {
            btnCrear.disabled = true;
            btnCrear.innerHTML = "<span>⏳ Creando Mesa...</span>";

            const payload = {
                numero_participantes: parseInt(inputParticipantes.value),
                mes_ganador_organizador: parseInt(selectMes.value),
                cantidad_aporte: inputAporte.value,
                direccion_organizador: organizerAddress.toUpperCase(),
            };

            const response = await fetch("/api/crear_junta/", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": document.querySelector("[name=csrfmiddlewaretoken]").value,
                },
                body: JSON.stringify(payload),
            });

            const data = await response.json();

            if (data.status === "ok") {
                resDiv.innerHTML = `<div class='alert alert-success'>✅ Mesa creada con éxito.</div>`;
                setTimeout(() => (window.location.href = `/junta/${data.codigo}/`), 1000);
            } else {
                throw new Error(data.message || "Error al crear");
            }
        } catch (err) {
            resDiv.innerHTML = `<div class='alert alert-danger'>❌ ${err.message}</div>`;
            btnCrear.disabled = false;
            btnCrear.textContent = "🚀 Crear Mesa de Ahorro";
        }
    });
});
