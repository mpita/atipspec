# Horno

Los encargos de una panadería: se apuntan en el mostrador o en la página, y cada mañana sale la hoja del día.

```bash
python3 -m horno nuevo "Ana Ruiz" 600111222 2027-03-05 pan:2 tarta:1 --nota "sin azúcar glas"
python3 -m horno lista
python3 -m horno ver 1
python3 -m horno hoja 2027-03-05
python3 -m horno exporta 2027-03-05
python3 -m horno servidor
```

Los encargos están en `datos/pedidos.json` y los productos en `datos/productos.json`. Lo que se exporta va a `salida/`.

Las pruebas: `python3 -m unittest discover -s tests`
