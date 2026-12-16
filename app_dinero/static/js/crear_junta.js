/**
 * crear_junta.js - Versión USDC (Base Sepolia)
 * 1 USDC = 1 USD fijo.
 */

let organizerAddress = null;
const BASE_SEPOLIA_CHAIN_ID = "0x14a34"; 

// 1. Verificación de Red
async function checkNetwork() {
    const chainId = await window.ethereum.request({ method: 'eth_chainId' });
    if (chainId !== BASE_SEPOLIA_CHAIN_ID) {
        alert("⚠️ Cambia tu red a Base Sepolia.");
        return false;
    }
    return true;
}

async function autoConnectWallet() {
    if (!window.ethereum) return;
    try {
        const accounts = await window.ethereum.request({ method: 'eth_accounts' });
        if (accounts.length > 0) {
            organizerAddress = accounts[0];
            const walletDisplay = document.getElementById("walletAddress");
            if (walletDisplay) {
                walletDisplay.textContent = `${organizerAddress.substring(0, 6)}...${organizerAddress.substring(38)}`;
                walletDisplay.classList.add("connected");
            }
            document.getElementById("btnCrearJunta").disabled = false;
        }
    } catch (err) { console.error("Error reconexión:", err); }
}

// 2. Cálculos dinámicos (USDC es 1:1 con USD)
function actualizarCalculos() {
    const numInput = document.getElementById("numero_participantes");
    const aporteInput = document.getElementById("cantidad_aporte");
    
    const num = parseInt(numInput.value || 0);
    const aporte = parseFloat(aporteInput.value || 0);

    // En USDC, el aporte es directamente el valor en USD
    const spanUSD = document.getElementById("aporteUSD");
    if (aporte > 0) {
        spanUSD.textContent = `$${aporte.toFixed(2)} USD`;
    }

    // Colateral en USDC: (Aporte * N) + 1%
    const spanColateral = document.getElementById("totalColateral");
    if (num >= 3 && aporte > 0) {
        const total = (aporte * num) * 1.01;
        // Mostramos 2 decimales para USDC por estética, aunque internamente use 6
        spanColateral.textContent = total.toFixed(2);
    } else {
        spanColateral.textContent = "0.00";
    }
}

// 3. Init & Events
document.addEventListener("DOMContentLoaded", async () => {
    await autoConnectWallet();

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
            opt.textContent = `Mes ${i} ${i === 1 ? '🥇' : ''}`;
            selectMes.appendChild(opt);
        }
        actualizarCalculos();
    });

    inputAporte.addEventListener("input", actualizarCalculos);
    inputParticipantes.dispatchEvent(new Event('input'));

    // 4. Envío al Backend
    btnCrear.addEventListener("click", async () => {
        const resDiv = document.getElementById("resultado");
        const isCorrectNetwork = await checkNetwork();
        if (!isCorrectNetwork) return;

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
                cantidad_aporte: inputAporte.value, // Django lo recibirá como string/decimal
                direccion_organizador: organizerAddress.toLowerCase()
            };

            const response = await fetch("/api/crear_junta/", {
                method: "POST",
                headers: { 
                    "Content-Type": "application/json", 
                    "X-CSRFToken": document.querySelector("[name=csrfmiddlewaretoken]").value 
                },
                body: JSON.stringify(payload)
            });

            const data = await response.json();

            if (data.status === "ok") {
                resDiv.innerHTML = `<div class='alert alert-success'>✅ Mesa creada con éxito.</div>`;
                setTimeout(() => window.location.href = `/junta/${data.codigo}/`, 1000);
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




































