// Tiny local shop for browser-driver tests: products, a localStorage cart, nothing else.
const PRODUCTS = [["Cheap Mouse", 9.99], ["Fancy Mouse", 49.0], ["Basic Keyboard", 19.5], ["Gaming Keyboard", 89.0]];
for (let i = 1; i <= 26; i++) PRODUCTS.push([`Cable ${i}`, i]);
const cart = () => JSON.parse(localStorage.getItem("cart") || "[]");
const save = (c) => localStorage.setItem("cart", JSON.stringify(c));
const money = (x) => "$" + x.toFixed(2);
function cartLink() {
  const a = document.getElementById("cartlink");
  if (a) a.textContent = `Cart (${cart().length})`;
}
