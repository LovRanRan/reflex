async function shopNav() {
  const cats = ["Keyboards", "Mice", "Monitors", "Cables"];
  const h = document.createElement("header");
  h.innerHTML = `<a class="brand" href="index.html">Mini Shop</a><nav aria-label="Main">` +
    cats.map((c) => `<a href="category.html?c=${c}">${c}</a>`).join(" ") +
    ` <a id="cartlink" href="cart.html">Cart</a> <a href="help.html" target="_blank">Help</a></nav>`;
  document.body.prepend(h);
  const cart = await api("/api/shop/cart");
  $("cartlink").textContent = `Cart (${cart.items.reduce((s, i) => s + i.qty, 0)})`;
}
shopNav.refresh = async () => {
  const cart = await api("/api/shop/cart");
  $("cartlink").textContent = `Cart (${cart.items.reduce((s, i) => s + i.qty, 0)})`;
};
