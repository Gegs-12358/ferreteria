// Usuarios (solo administrador). La tienda reenvía a auth con el token de la sesión: no pasa por el navegador.
const API_URL = "/api/usuarios/";

// Si algo falla, lo muestra en vez de seguir como si nada
async function revisar(res, exito) {
    if (res.ok) {
        if (exito) alert(exito);
        return res;
    }
    let mensaje = "No se pudo completar la acción.";
    try { mensaje = (await res.json()).error || mensaje; } catch (e) { /* respuesta sin JSON */ }
    if (res.status === 401) window.location.href = "/iniciar_sesion/";
    alert(mensaje);
    throw new Error(mensaje);
}

function pedir(url, opciones) {
    return fetch(url, { credentials: "same-origin", ...opciones, headers: cabecerasSeguras((opciones || {}).headers) });
}

function filaUsuario(usuario) {
    const id = escaparHtml(usuario.id);
    return `
        <tr>
            <td>${id}</td>
            <td>
                <button class="btn btn-warning btn-sm" onclick="editarUsuario('${id}')"><i class="fas fa-edit"></i></button>
                <button class="btn btn-danger btn-sm" onclick="eliminarUsuario('${id}')"><i class="fas fa-trash"></i></button>
            </td>
            <td>${escaparHtml(usuario.nombre)}</td>
            <td>${escaparHtml(usuario.apellido)}</td>
            <td>${escaparHtml(usuario.email)}</td>
            <td>${escaparHtml(usuario.telefono)}</td>
            <td>${usuario.fechaNacimiento ? escaparHtml(usuario.fechaNacimiento.substring(0, 10)) : ""}</td>
            <td>${escaparHtml(usuario.direccion)}</td>
            <td>${escaparHtml(usuario.tipoCliente)}</td>
            <td>${usuario.newsletter ? "Sí" : "No"}</td>
            <td>${escaparHtml(usuario.rol || (usuario.roles && usuario.roles.length > 0 ? usuario.roles[0].nombre : ""))}</td>
        </tr>`;
}

// Lista todos los usuarios, o los que coinciden con la búsqueda
function listarUsuarios(busqueda) {
    const q = (busqueda || "").toLowerCase();
    pedir(API_URL)
        .then(res => revisar(res))
        .then(res => res.json())
        .then(usuarios => {
            const visibles = q ? usuarios.filter(u =>
                [u.nombre, u.apellido, u.email].some(campo => campo && campo.toLowerCase().includes(q))) : usuarios;
            document.getElementById("tabla-usuarios").innerHTML = visibles.map(filaUsuario).join("");
        })
        .catch(() => {});
}

document.addEventListener("DOMContentLoaded", () => listarUsuarios());

// Crear o actualizar usuario
document.getElementById("form-usuario").addEventListener("submit", function (e) {
    e.preventDefault();
    const id = document.getElementById("usuario-id").value;
    const datos = {
        nombre: document.getElementById("usuario-nombre").value,
        apellido: document.getElementById("usuario-apellido").value,
        email: document.getElementById("usuario-email").value,
        correoPersonal: document.getElementById("usuario-correo-personal").value,
        password: document.getElementById("usuario-password").value,
        telefono: document.getElementById("usuario-telefono").value,
        fechaNacimiento: document.getElementById("usuario-fecha-nacimiento").value,
        direccion: document.getElementById("usuario-direccion").value,
        tipoCliente: document.getElementById("usuario-tipo-cliente").value,
        newsletter: document.getElementById("usuario-newsletter").value === "true",
        rol: document.getElementById("usuario-rol").value
    };
    const exito = id
        ? (datos.password ? "Usuario actualizado. La contraseña nueva es temporal: deberá cambiarla al entrar." : "Usuario actualizado.")
        : "Usuario creado. Deberá cambiar su contraseña temporal en su primer inicio de sesión.";
    pedir(id ? `${API_URL}${id}/` : API_URL, {
        method: id ? "PUT" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(datos)
    })
        .then(res => revisar(res, exito))
        .then(() => {
            this.reset();
            document.getElementById("usuario-id").value = "";
            listarUsuarios();
        })
        .catch(() => {});
});

// Cargar un usuario en el formulario para editarlo
window.editarUsuario = function (id) {
    pedir(`${API_URL}${id}/`)
        .then(res => revisar(res))
        .then(res => res.json())
        .then(usuario => {
            document.getElementById("usuario-id").value = usuario.id;
            document.getElementById("usuario-nombre").value = usuario.nombre || "";
            document.getElementById("usuario-apellido").value = usuario.apellido || "";
            document.getElementById("usuario-email").value = usuario.email || "";
            document.getElementById("usuario-correo-personal").value = usuario.correoPersonal || "";
            document.getElementById("usuario-password").value = "";
            document.getElementById("usuario-telefono").value = usuario.telefono || "";
            document.getElementById("usuario-fecha-nacimiento").value = usuario.fechaNacimiento ? usuario.fechaNacimiento.substring(0, 10) : "";
            document.getElementById("usuario-direccion").value = usuario.direccion || "";
            document.getElementById("usuario-tipo-cliente").value = usuario.tipoCliente || "";
            document.getElementById("usuario-newsletter").value = usuario.newsletter ? "true" : "false";
            document.getElementById("usuario-rol").value = usuario.rol || "";
        })
        .catch(() => {});
};

window.eliminarUsuario = function (id) {
    if (!confirm("¿Seguro que deseas eliminar este usuario?")) return;
    pedir(`${API_URL}${id}/`, { method: "DELETE" })
        .then(res => revisar(res))
        .then(() => listarUsuarios())
        .catch(() => {});
};

// Buscador
document.getElementById("form-busqueda-usuarios").addEventListener("submit", function (e) {
    e.preventDefault();
    listarUsuarios(document.getElementById("buscador-usuarios").value);
});
document.getElementById("btn-limpiar-busqueda-usuarios").addEventListener("click", function () {
    document.getElementById("buscador-usuarios").value = "";
    listarUsuarios();
});
