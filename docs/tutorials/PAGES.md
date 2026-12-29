# Several pages

You'll build a small cookbook: a list, a page for each recipe, and a search that a link can lead to. Links, the back button and bookmarks work as people expect, without loading a whole page each time.

Set up a project called `recipes` as in [the overview](README.md#a-new-project).

## 1. Say which pages there are

An `enum` names the pages, and the model holds the one that the tab is on:

```blood
namespace recipes

pub struct Recipe { id: str, name: str, text: str }

@derive(Eq, Show)
pub enum Page {
    List
    One { id: str }
    Search { words: str }
}

pub struct Book { recipes: Vec<Recipe>, page: Page }

impl Default for Book {
    fn default() -> Book {
        Book {
            recipes: [
                Recipe { id: "pancakes", name: "Pancakes", text: "Flour, milk and eggs. Fry them in butter." }
                Recipe { id: "tomato-soup", name: "Tomato soup", text: "Tomatoes, an onion, stock. Cook for 20 minutes." }
                Recipe { id: "bread", name: "Bread", text: "Flour, water, salt, yeast, and a night of patience." }
            ]
            page: .List
        }
    }
}

@derive(std.Json, Copy)
pub enum Msg {
    /// Sent while the search words are typed.
    Find
}

priv fn find(all: Vec<Recipe>, id: str) -> Option<view Recipe> from { all } {
    for i in 0..all.len() { if all[i].id == id { return all.get_view(i) } }
    .None
}
```

## 2. From an address to a page

dreyri calls `visit` for the first page of a tab, and again for each link and each step back. It answers whether
the address exists. For `false` the browser gets a real 404:

```blood
impl dreyri.Live<Msg> for Book {
    fn visit(mut m: Book, url: dreyri.Url, mut _fx: dreyri.Effects<Msg>) -> bool {
        if url.at("/") is .Some(_) { m.page = .List; return true }
        if url.at("/search") is .Some(_) { m.page = .Search(url.get("q")); return true }
        if url.at("/recipes/{id}") is .Some(p) {
            if find(m.recipes, p.get("id")) is .None { return false }
            m.page = .One(p.get("id"))
            return true
        }
        false
    }

    fn title(m: Book) -> str {
        match m.page {
            .List => "Recipes"
            .One(id) => if find(m.recipes, id) is .Some(r) { r.name.clone() } else { "Recipes" }
            .Search(words) => "Search: $words"
        }
    }
```

`{id}` stands for one part of the path. It comes from the address bar, so it can be anything: look it up, as here,
or parse it, before you use it.

## 3. Search as you type

`v.input` sends its message when the typing pauses, not for every letter. The message says that something was
typed, and the text comes in `input`. `fx.replace` then takes the tab to the address with those words: dreyri calls
`visit`, which already knows what to do, and the address bar follows:

```blood
    fn update(mut m: Book, msg: Msg, input: dreyri.Input, mut fx: dreyri.Effects<Msg>) {
        match msg {
            .Find => {
                let path = "/search?q="
                std.url.encode_component(mut path, input.get("q"))
                fx.replace(path)
            }
        }
    }
```

`encode_component` is for words such as `salt & pepper`, where the `&` would end the value. With `fx.go` in place of
`fx.replace`, each pause in the typing would be one more step for the back button. Use `fx.go` when something new
has a page of its own, such as a recipe that was just saved.

## 4. Show the page

`v.link` makes an ordinary link. A click on it changes the page in place, and a click with Ctrl still opens a
new tab:

```blood
    fn view(m: Book, mut v: dreyri.View<Msg>) {
        v.el("nav", [], { mut v =>
            v.link([], "/", "All recipes")
            v.text(" ")
            v.link([], "/search?q=flour", "With flour")
        })
        match m.page {
            .List => { v.leaf("h1", [], "Recipes"); listed(m.recipes, "", mut v) }
            .One(id) => if find(m.recipes, id) is .Some(r) {
                v.leaf("h1", [], r.name)
                v.leaf("p", [], r.text)
            }
            .Search(words) => {
                v.leaf("h1", [], "Search")
                v.input([("name", "q"), ("type", "search"), ("maxlength", "100"), ("aria-label", "Search"), ("value", words.clone())], .Find)
                listed(m.recipes, words, mut v)
            }
        }
    }
}

priv fn listed(all: Vec<Recipe>, words: str, mut v: dreyri.View<Msg>) {
    let wanted = std.text.lower(words)
    v.el("ul", [], { mut v =>
        for r in all {
            if !matches(r, wanted) { continue }
            v.el("li", [("id", r.id.clone())], { mut v => v.link([], "/recipes/${r.id}", r.name) })
        }
    })
}

priv fn matches(r: Recipe, wanted: str) -> bool { std.text.lower("${r.name} ${r.text}").contains(wanted) }
```

Each `li` has an `id`, so the browser script knows which one is which when the list changes.

## 5. Start it

```blood
@derive(dreyri.App)
priv struct App { model: Book, msg: Msg }

pub fn main() fails { std.sys.IoError, http.RouteConflict } {
    provide { std.sys.Host, App.Live(dreyri.Store.new<Book>()) } {
        std.sys.Stdio.eprintln("http://localhost:8080")
        dreyri.serve(8080)?
    }
}
```

Open a recipe, go back, and try `/recipes/cake`: that is a 404. Then search for something and reload
the page: the words are in the address, so they are still there.

## 6. Test it

`visit` is a function like any other, so the test needs no browser:

```blood
test "an address leads to its page, or nowhere" {
    let m: Book = Default.default()
    let fx: dreyri.Effects<Msg> = dreyri.Effects.new()
    for (address, exists) in [("/", true), ("/recipes/bread", true), ("/recipes/cake", false), ("/recipes", false), ("/search?q=salt", true)] {
        let url = dreyri.Url.parse(address) ?? return
        assert dreyri.Live.visit(mut m, url, mut fx) == exists
    }
    assert m.page == .Search("salt")
}

test "the search doesn't care about capitals" {
    let r = Recipe { id: "bread", name: "Bread", text: "Flour and water" }
    assert matches(r, "flour") && matches(r, "bread") && matches(r, "") && !matches(r, "milk")
}
```

## Where to go next

- [`examples/notes`](../../examples/notes/main.blood) adds notes, and shows what is wrong with a field next to it.
- Here each tab has its own copy of the recipes. [The guestbook](../TUTORIAL.md) shares them through a database.
