/**
 * ver_junta.js - Versión Stellar Soroban v2 (MetaMask + Stellar Snap)
 * USDC Stellar (7 decimales, 1 USDC = 10,000,000 stroops)
 */

let userAddress = null;
let jd = null;

document.addEventListener('DOMContentLoaded', async () => {
    const scriptTag = document.getElementById('juntaDataJSON');
    if (!scriptTag) {
        console.error("No se encontró el JSON de la junta");
        return;
    }

    try {
        jd = JSON.parse(scriptTag.textContent);
        console.log("📦 Datos de la Junta cargados (Soroban):", jd);

        actualizarMontosUI(jd);
        popularMeses(jd);

        if (window.StellarWallet) {
            const addr = window.StellarWallet.getAddress();
            if (addr) {
                await manejarConexionExitosa(addr);
            } else {
                const walletLabel = document.getElementById('walletAddress');
                if (walletLabel) walletLabel.textContent = "Wallet Desconectada";
                prepararBotonParaConectar();
            }

            window.addEventListener('stellar:connected', async (e) => {
                if (e.detail && e.detail.address) {
                    await manejarConexionExitosa(e.detail.address);
                }
            });
        } else {
            prepararBotonParaConectar();
        }

        if (jd.estado !== "ABIERTA") {
            actualizarReloj(jd);
        }
    } catch (error) {
        console.error("Error en la inicialización:", error);
    }
});

async function manejarConexionExitosa(address) {
    if (!jd) {
        console.error("❌ Datos de la junta no cargados aún.");
        return;
    }

    userAddress = address.trim().toUpperCase();

    const badge = document.getElementById('walletAddress');
    if (badge) {
        badge.textContent = `${userAddress.slice(0, 6)}...${userAddress.slice(-4)}`;
        badge.classList.add('connected');
    }

    console.log("✅ Sesión Stellar iniciada para:", userAddress);

    const adminPanel = document.getElementById('adminPanel');
    const orgAddr = (jd.direccion_organizador || "").toUpperCase();
    const esOrganizador = userAddress === orgAddr;

    if (adminPanel) {
        if (esOrganizador) {
            adminPanel.style.display = 'block';
            const btnLiquidar = document.getElementById('btnLiquidarRonda');
            if (btnLiquidar) {
                btnLiquidar.onclick = () => ejecutarLiquidacionManual(jd);
            }
        } else {
            adminPanel.style.display = 'none';
        }
    }

    try {
        popularMeses(jd);
        validarInterfazSegunUsuario(jd);
    } catch (error) {
        console.error("Error al renderizar componentes de usuario:", error);
    }
}

function prepararBotonParaConectar() {
    const btn = document.getElementById("btnPagarColateral");
    if (btn) {
        btn.disabled = false;
        btn.textContent = "1. Conectar Wallet para Participar";
        btn.onclick = async () => {
            try {
                if (!window.StellarWallet) {
                    alert("No se detectó el adaptador Stellar Wallet.");
                    return;
                }
                const addr = await window.StellarWallet.connect();
                await manejarConexionExitosa(addr);
            } catch (e) {
                console.error("Conexión rechazada:", e);
                alert(e.message || "No se pudo conectar MetaMask (Stellar Snap).");
            }
        };
    }
}

function popularMeses(data) {
    const select = document.getElementById("selectMesParticipante");
    if (!select) return;

    const orgAddr = (data.direccion_organizador || "").toUpperCase();
    const isOrg = userAddress === orgAddr;
    const ocupados = data.meses_ocupados || [];
    const participanteMeses = data.participante_meses || {};
    const miMesYaElegido = participanteMeses[userAddress];

    if (miMesYaElegido || isOrg) {
        const mesAsignado = miMesYaElegido || data.mes_ganador_organizador;
        select.innerHTML = `<option value="${mesAsignado}">Mes ${mesAsignado} (Asignado)</option>`;
        select.disabled = true;
        return;
    }

    let html = '<option value="" selected disabled>Selecciona mes de cobro...</option>';
    for (let i = 1; i <= data.numero_participantes; i++) {
        const estaOcupado = (i === data.mes_ganador_organizador) || ocupados.includes(i);
        html += `<option value="${i}" ${estaOcupado ? 'disabled' : ''}>
            Mes ${i} ${estaOcupado ? '🔒 Ocupado' : '✨ Disponible'}
        </option>`;
    }
    select.innerHTML = html;
    select.disabled = false;
}

function actualizarMontosUI(data) {
    const elMontoPozo = document.getElementById("montoMostrado");
    const elMontoInscripcion = document.getElementById("montoColateralInscripcion");

    if (!data) return;

    const aporteBase = parseFloat(data.cantidad_aporte.toString().replace(',', '.'));
    const n = data.numero_participantes;
    const pozoBruto = aporteBase * n;

    const mesActual = parseInt(data.mes_actual) || 1;
    const tasaDescuento = Math.max(0, 0.054 - (0.006 * (mesActual - 1)));
    const pozoNetoGanador = pozoBruto * (1 - tasaDescuento);
    const colateral101 = pozoBruto * 1.01;

    if (elMontoPozo) {
        elMontoPozo.textContent = pozoNetoGanador.toFixed(2);
    }

    if (elMontoInscripcion) {
        elMontoInscripcion.textContent = colateral101.toFixed(2);
    }

    const elDetalle = document.getElementById("detalleMontos");
    if (elDetalle) {
        const pagoIndividual = (aporteBase * 1.01).toFixed(2);
        elDetalle.innerHTML = `
            <small class="text-muted">
                Pago mensual: ${pagoIndividual} USDC (inc. 1% comisión)<br>
                Garantía total requerida: ${colateral101.toFixed(2)} USDC
            </small>
        `;
    }
}

function validarInterfazSegunUsuario(data) {
    const btnAporte = document.getElementById("btnPagarAporte");
    const btnColateral = document.getElementById("btnPagarColateral");
    const msgEspera = document.getElementById("msgEspera");

    const datosUsuario = (data.participantes || []).find(
        p => (p.direccion || "").toUpperCase() === userAddress
    );

    const yaPagoColateral = datosUsuario?.pago_colateral || false;
    const yaPagoMes = datosUsuario?.pago_aporte_mes_actual || false;

    if (data.estado === "ABIERTA" && btnColateral) {
        if (yaPagoColateral) {
            btnColateral.disabled = true;
            btnColateral.style.backgroundColor = "#28a745";
            btnColateral.textContent = "✅ Ya estás Inscrito";
        } else {
            btnColateral.disabled = false;
            btnColateral.textContent = "Pagar Garantía e Inscribirse";
            btnColateral.onclick = () => ejecutarTransaccion("COLATERAL");
        }
    }

    if (data.estado === "ACTIVA" && btnAporte) {
        if (yaPagoMes) {
            btnAporte.style.display = "none";
            if (msgEspera) msgEspera.style.display = "block";
        } else if (yaPagoColateral) {
            btnAporte.style.display = "block";
            btnAporte.disabled = false;
            btnAporte.onclick = () => ejecutarTransaccion("APORTE");
        } else {
            if (msgEspera) {
                msgEspera.style.display = "block";
                msgEspera.className = "alert alert-danger";
                msgEspera.textContent = "❌ No participas en esta junta.";
            }
        }
    }
}

async function ejecutarTransaccion(tipo) {
    const resDiv = document.getElementById("resultado");

    try {
        setBotonesCargando(true);

        if (!userAddress) {
            const addr = await window.StellarWallet.connect();
            await manejarConexionExitosa(addr);
        }

        const cantidadAporteClean = jd.cantidad_aporte.toString().replace(',', '.');
        const aporteBase = parseFloat(cantidadAporteClean);

        let mesParaBackend;
        let montoFinalUSDC;

        if (tipo === "COLATERAL") {
            const selectMes = document.getElementById("selectMesParticipante");
            if (!selectMes || !selectMes.value) {
                throw new Error("Selecciona un mes de cobro.");
            }
            mesParaBackend = parseInt(selectMes.value);
            montoFinalUSDC = (aporteBase * jd.numero_participantes * 1.01).toFixed(7);
        } else {
            mesParaBackend = parseInt(jd.mes_actual);
            montoFinalUSDC = (aporteBase * 1.01).toFixed(7);
        }

        const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]')?.value || "";

        // 1. Preparar y simular XDR en el backend
        resDiv.innerHTML = `<div class='alert alert-info'>🧮 Preparando transacción Soroban (${tipo})...</div>`;
        const prepResp = await fetch("/api/stellar/preparar_tx/", {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
            body: JSON.stringify({
                tipo,
                blockchain_id: jd.blockchain_id,
                wallet: userAddress.toUpperCase()
            })
        });
        const prepData = await prepResp.json();
        if (prepData.status !== "ok" || !prepData.xdr) {
            throw new Error(prepData.message || "No se pudo preparar la transacción XDR.");
        }

        // 2. Firmar XDR con MetaMask (Stellar Snap)
        resDiv.innerHTML = `<div class='alert alert-warning'>✍️ Firma la transacción en MetaMask (Stellar Snap)...</div>`;
        const signedXdr = await window.StellarWallet.signTransaction(prepData.xdr);
        if (!signedXdr) {
            throw new Error("No se obtuvo la transacción firmada desde MetaMask.");
        }

        // 3. Enviar XDR firmado a Soroban Testnet
        resDiv.innerHTML = `<div class='alert alert-warning'>🚀 Enviando a Stellar Testnet...</div>`;
        const sendResp = await fetch("/api/stellar/enviar_tx/", {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
            body: JSON.stringify({ signed_xdr: signedXdr })
        });
        const sendData = await sendResp.json();
        if (sendData.status !== "ok" || !sendData.tx_hash) {
            throw new Error(sendData.message || "Error al enviar la transacción a Soroban.");
        }

        // 4. Sincronizar con Django usando el tx_hash real
        resDiv.innerHTML = `<div class='alert alert-info'>📡 Confirmando en el servidor...</div>`;
        const urlApi = (tipo === "COLATERAL")
            ? "/api/confirmar_pago_colateral/"
            : "/api/confirmar_pago_aporte/";

        const djangoResponse = await fetch(urlApi, {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
            body: JSON.stringify({
                junta_id: jd.id,
                blockchain_id: jd.blockchain_id,
                wallet: userAddress.toUpperCase(),
                tx_hash: sendData.tx_hash,
                mes_elegido: mesParaBackend,
                monto_pagado: montoFinalUSDC
            })
        });

        const djangoData = await djangoResponse.json();

        if (djangoData.status === "error" && djangoData.message.includes("Ya")) {
            resDiv.innerHTML = `<div class='alert alert-warning'>⚠️ ${djangoData.message}</div>`;
            setTimeout(() => location.reload(), 2000);
            return;
        }

        if (djangoData.status === "ok") {
            resDiv.innerHTML = `<div class='alert alert-success'>✅ ¡Pago confirmado exitosamente!</div>`;
            setTimeout(() => location.reload(), 1500);
        } else {
            resDiv.innerHTML = `<div class='alert alert-danger'>❌ Error: ${djangoData.message}</div>`;
            setBotonesCargando(false);
        }
    } catch (err) {
        console.error("Error:", err);
        resDiv.innerHTML = `<div class='alert alert-danger'>❌ ${err.message}</div>`;
        setBotonesCargando(false);
    }
}

function setBotonesCargando(estado) {
    const b1 = document.getElementById("btnPagarAporte");
    const b2 = document.getElementById("btnPagarColateral");
    if (b1) b1.disabled = estado;
    if (b2) b2.disabled = estado;
}

function actualizarReloj(jd) {
    const timerSpan = document.getElementById("timerRonda");
    if (!timerSpan) return;

    if (jd.estado === "TERMINADA" || jd.estado === "FINALIZADA") {
        timerSpan.innerHTML = "<b>FINALIZADA</b>";
        return;
    }

    const duracionMs = (jd.estado === "DESCANSO") ? (5 * 60 * 1000) : (15 * 60 * 1000);
    const inicio = new Date(jd.fecha_inicio_activa).getTime();
    const finEvento = inicio + duracionMs;

    const intervalo = setInterval(() => {
        const ahora = new Date().getTime();
        const dist = finEvento - ahora;

        if (dist <= 0) {
            clearInterval(intervalo);
            timerSpan.innerHTML = "<b>EXPIRADO</b>";

            const llaveStorage = 'last_reload_' + jd.codigo;
            const ultimaRecarga = sessionStorage.getItem(llaveStorage);
            const ahoraMs = Date.now();

            if (!ultimaRecarga || (ahoraMs - parseInt(ultimaRecarga) > 15000)) {
                sessionStorage.setItem(llaveStorage, ahoraMs);
                location.reload();
            } else {
                timerSpan.innerHTML = "<b>ESPERANDO SERVIDOR...</b>";
            }
            return;
        }

        const m = Math.floor((dist % (1000 * 60 * 60)) / (1000 * 60));
        const s = Math.floor((dist % (1000 * 60)) / 1000);
        timerSpan.innerHTML = `<b>${m}:${s.toString().padStart(2, '0')}</b>`;
    }, 1000);
}

async function ejecutarLiquidacionManual(jd) {
    if (!confirm("¿Deseas procesar la liquidación ahora?")) return;
    const btn = document.getElementById('btnLiquidarRonda');
    btn.disabled = true;
    try {
        const response = await fetch(`/api/liquidar_ronda/${jd.codigo}/`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': document.querySelector('[name=csrfmiddlewaretoken]')?.value
            }
        });
        const data = await response.json();
        if (data.status === 'ok') {
            alert("✅ Éxito");
            location.reload();
        } else {
            alert("❌ " + data.message);
        }
    } catch (err) {
        alert("Error de servidor");
    } finally {
        btn.disabled = false;
    }
}
