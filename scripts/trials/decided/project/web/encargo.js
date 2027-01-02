const formulario = document.querySelector("#encargo");
const lista = document.querySelector("#productos");

function euros(centimos) {
  return (centimos / 100).toFixed(2).replace(".", ",") + " €";
}

async function pinta() {
  const productos = await (await fetch("/productos")).json();
  for (const [clave, producto] of Object.entries(productos)) {
    const fila = document.createElement("li");
    fila.innerHTML = `
      <span class="nombre">${producto.nombre}</span>
      <span class="precio">${euros(producto.precio)}</span>
      <span class="alergenos">Contiene: ${producto.alergenos.join(", ")}</span>
      <input type="number" min="0" value="0" name="${clave}" class="cantidad">`;
    lista.append(fila);
  }
}

formulario.addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const lineas = {};
  for (const campo of lista.querySelectorAll(".cantidad")) {
    if (Number(campo.value) > 0) lineas[campo.name] = Number(campo.value);
  }
  const { cliente, telefono, dia, nota } = Object.fromEntries(new FormData(formulario));
  await fetch("/pedidos", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ cliente, telefono, dia, nota, lineas }),
  });
  formulario.reset();
});

pinta();
