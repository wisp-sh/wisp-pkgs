import org.jsoup.Jsoup;
import org.jsoup.nodes.Document;
import org.jsoup.nodes.Element;
import org.jsoup.select.Elements;
import org.teavm.interop.Export;

public final class Wrapper {
    static StringBuilder html = new StringBuilder();
    static StringBuilder css = new StringBuilder();
    static String output = "";
    @Export(name="reset") public static int reset(int slot) {
        if (slot == 0) html.setLength(0);
        else if (slot == 1) css.setLength(0);
        else return -1;
        output = ""; return 0;
    }
    @Export(name="push") public static int push(int slot, int cp) {
        if (cp < 0 || cp > 0x10ffff || (cp >= 0xd800 && cp <= 0xdfff)) return -1;
        if (slot == 0) html.appendCodePoint(cp);
        else if (slot == 1) css.appendCodePoint(cp);
        else return -1;
        return 0;
    }
    @Export(name="select") public static int select() {
        try {
            Document doc = Jsoup.parse(html.toString());
            Elements matches = doc.select(css.toString());
            StringBuilder result = new StringBuilder();
            int position = 0;
            for (Element item : matches) {
                if (position++ > 0) result.append('\n');
                result.append(item.text());
            }
            output = result.toString(); return matches.size();
        } catch (RuntimeException e) { output = e.getMessage(); return -1; }
    }
    @Export(name="length") public static int length() { return output.codePointCount(0, output.length()); }
    @Export(name="codepoint") public static int codepoint(int index) {
        if (index < 0 || index >= length()) return -1;
        return output.codePointAt(output.offsetByCodePoints(0, index));
    }
    static void check(boolean value, String label) {
        if (!value) throw new IllegalStateException(label);
        System.out.println("PASS " + label);
    }
    public static void main(String[] args) {
        // Explicit --selftest keeps Component initialization free of fixture state.
        if (args.length == 0) return;
        html.append("<ul><li class='x'>λ &amp; 世界<li>skip<li class='x'>🌾</ul>");
        css.append("ul > li.x");
        check(select() == 2 && output.equals("λ & 世界\n🌾"), "HTML repair, CSS, entities and Unicode");
        check(select() == 2 && length() == 8, "repeated calls and scalar output");
        css.setLength(0); css.append("[");
        check(select() == -1 && length() > 0, "invalid CSS error");
        check(push(0, 0xd800) == -1 && reset(5) == -1, "invalid scalar arguments");
    }
}
