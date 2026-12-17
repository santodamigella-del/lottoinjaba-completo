package com.example.lottoinjava.desktop;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;

/**
 * SuperEnalotto - scanner di spie: prova tutte le spie 1-90 e le ordina per il valore aggiunto rispetto a giocare
 * gli stessi numeri senza spia (walk-forward, secondo periodo, lettura onesta).
 * Stessa logica dello scanner della versione Android (SuperEnalottoCore), su array semplici: nessuna dipendenza da JavaFX.
 */
final class SuperEnalottoScanner {

    private SuperEnalottoScanner() { }

    private static boolean contiene(int[] v, int x) {
        for (int y : v) if (y == x) return true;
        return false;
    }

    static final int MIN_STORICO = 8;
    /** Cicli minimi per valutare una spia (walk-forward + abbastanza cicli testati). */
    static final int MIN_CICLI_SCAN = MIN_STORICO + 15;
    private static final int RIGHE_SCAN = 20;

    static final class RigaScan {
        public int spia, cicli, wfHit, wfProve, h2, n2, colpiRimasti = -1;
        public double wfPct, zB, pct2, z2B;
        public boolean due;
        public final List<Integer> numeri = new ArrayList<>();
    }

    static final class RisultatoScan {
        public final List<RigaScan> righe = new ArrayList<>();
        public int valutate, saltate, split;
        public double pCaso, pBase;
        public boolean haBase;
        public String report;
        RigaScan migliore() { return righe.isEmpty() ? null : righe.get(0); }
    }

    private static final class EsitoScan {
        int cicli, wfHit, wfProve, h2, n2;
        boolean due;
        final List<Integer> numeri = new ArrayList<>();
    }

    private static double comb(int n, int k) {
        if (k < 0 || k > n) return 0;
        double r = 1;
        for (int i = 0; i < k; i++) r = r * (n - i) / (i + 1);
        return r;
    }

    /** Probabilità che una sestina contenga almeno "tipo" dei k numeri giocati. */
    private static double probSestina(int k, int tipo) {
        double p = 0;
        for (int x = tipo; x <= Math.min(k, 6); x++) p += comb(k, x) * comb(90 - k, 6 - x) / comb(90, 6);
        return p;
    }

    private static double zScoreScan(int hit, int prove, double p) {
        if (prove <= 0 || p <= 0 || p >= 1) return 0;
        return (hit - prove * p) / Math.sqrt(prove * p * (1 - p));
    }

    private static List<Integer> primiKScan(int[] cicli, int[] freq, boolean[] escludi, int k) {
        List<Integer> cand = new ArrayList<>();
        for (int x = 1; x <= 90; x++) if (!escludi[x]) cand.add(x);
        Collections.sort(cand, (a, b) -> {
            int c = Integer.compare(cicli[b], cicli[a]);
            if (c != 0) return c;
            c = Integer.compare(freq[b], freq[a]);
            return c != 0 ? c : Integer.compare(a, b);
        });
        return new ArrayList<>(cand.subList(0, Math.min(k, cand.size())));
    }

    private static void accumulaScan(int[][] num, int i, int colpi, int[] cicli, int[] freq) {
        int[] cnt = new int[91];
        for (int j = i + 1; j <= i + colpi; j++) for (int x : num[j]) cnt[x]++;
        for (int x = 1; x <= 90; x++) if (cnt[x] > 0) { cicli[x]++; freq[x] += cnt[x]; }
    }

    private static boolean successoScan(int[][] num, int i, int colpi, boolean[] g, int tipo) {
        for (int j = i + 1; j <= i + colpi; j++) {
            int m = 0;
            for (int x : num[j]) if (g[x]) m++;
            if (m >= tipo) return true;
        }
        return false;
    }

    private static EsitoScan valutaScan(int[][] num, int[] anno, List<Integer> ev, boolean[] escludi, int colpi, int k, int tipo,
                                        int split, boolean dividi) {
        EsitoScan r = new EsitoScan();
        r.cicli = ev.size();
        int[] cicli = new int[91], freq = new int[91];
        for (int q = 0; q < ev.size(); q++) {
            int i = ev.get(q);
            if (q >= MIN_STORICO) {
                boolean[] g = new boolean[91];
                for (int x : primiKScan(cicli, freq, escludi, k)) g[x] = true;
                r.wfProve++;
                if (successoScan(num, i, colpi, g, tipo)) r.wfHit++;
            }
            accumulaScan(num, i, colpi, cicli, freq);
        }
        r.numeri.addAll(primiKScan(cicli, freq, escludi, k));
        if (dividi) {
            int[] c2 = new int[91], f2 = new int[91];
            int nTrain = 0;
            List<Integer> test = new ArrayList<>();
            for (int i : ev) {
                if (anno[i + colpi] < split) { accumulaScan(num, i, colpi, c2, f2); nTrain++; }
                else if (anno[i] >= split) test.add(i);
            }
            if (nTrain >= MIN_STORICO && !test.isEmpty()) {
                boolean[] g2 = new boolean[91];
                for (int x : primiKScan(c2, f2, escludi, k)) g2[x] = true;
                for (int i : test) { r.n2++; if (successoScan(num, i, colpi, g2, tipo)) r.h2++; }
                r.due = r.n2 > 0;
            }
        }
        return r;
    }

    /**
     * Prova tutte le spie 1-90 sul periodo e le ordina per il valore aggiunto rispetto alla base senza spia
     * (walk-forward: i numeri di ogni ciclo sono scelti solo con i cicli precedenti). Controlli: secondo periodo e
     * lettura onesta (quante spie "buone" ci si attende per puro caso).
     * @param k    numeri da giocare (2-10)
     * @param tipo almeno quanti dei k numeri nella stessa estrazione: 2 = ambo, 3 = terno, 4 = quaterna
     */
    static RisultatoScan scanner(LocalDate[] date, int[][] numeri, int colpi, int k, int tipo) {
        if (date == null || date.length == 0) throw new IllegalArgumentException("Nessuna estrazione nel periodo selezionato.");
        if (colpi < 1 || colpi > 50) throw new IllegalArgumentException("I colpi devono essere tra 1 e 50.");
        if (k < 2 || k > 10) throw new IllegalArgumentException("I numeri da giocare devono essere tra 2 e 10.");
        if (tipo < 2 || tipo > 4 || tipo > k) throw new IllegalArgumentException("La combinazione deve essere ambo, terno o quaterna, con almeno altrettanti numeri.");
        final int n = date.length;
        if (n < colpi + MIN_CICLI_SCAN) throw new IllegalArgumentException("Servono almeno " + (colpi + MIN_CICLI_SCAN) + " estrazioni nel periodo.");
        final int[][] num = numeri;
        final int[] anno = new int[n];
        for (int i = 0; i < n; i++) anno[i] = date[i].getYear();
        int y0 = anno[0], y1 = anno[n - 1];
        int split = (int) Math.round(y0 + (y1 - y0 + 1) * 0.7);
        boolean dividi = split > y0 && split <= y1;

        RisultatoScan res = new RisultatoScan();
        res.split = split;
        res.pCaso = 1 - Math.pow(1 - probSestina(k, tipo), colpi);
        List<Integer> tutti = new ArrayList<>();
        for (int i = 0; i + colpi < n; i++) tutti.add(i);
        EsitoScan base = valutaScan(num, anno, tutti, new boolean[91], colpi, k, tipo, split, dividi);
        res.haBase = base.wfProve > 0;
        res.pBase = res.haBase ? base.wfHit / (double) base.wfProve : res.pCaso;
        final double pB2 = base.due ? base.h2 / (double) base.n2 : res.pCaso;

        for (int sp = 1; sp <= 90; sp++) {
            List<Integer> ev = new ArrayList<>();
            int aperto = -1;
            for (int i = 0; i < n; i++) {
                if (!contiene(num[i], sp)) continue;
                if (i + colpi < n) ev.add(i); else aperto = i;
            }
            if (ev.size() < MIN_CICLI_SCAN) { res.saltate++; continue; }
            boolean[] escludi = new boolean[91];
            escludi[sp] = true;
            EsitoScan e = valutaScan(num, anno, ev, escludi, colpi, k, tipo, split, dividi);
            if (e.wfProve == 0) { res.saltate++; continue; }
            RigaScan r = new RigaScan();
            r.spia = sp;
            r.cicli = e.cicli;
            r.wfHit = e.wfHit;
            r.wfProve = e.wfProve;
            r.wfPct = e.wfHit * 100.0 / e.wfProve;
            r.zB = zScoreScan(e.wfHit, e.wfProve, res.pBase);
            r.due = e.due;
            r.h2 = e.h2;
            r.n2 = e.n2;
            if (e.due) { r.pct2 = e.h2 * 100.0 / e.n2; r.z2B = zScoreScan(e.h2, e.n2, pB2); }
            r.numeri.addAll(e.numeri);
            if (aperto >= 0) r.colpiRimasti = colpi - (n - 1 - aperto);
            res.righe.add(r);
        }
        res.valutate = res.righe.size();
        Collections.sort(res.righe, (a, b) -> {
            int c = Double.compare(b.zB, a.zB);
            if (c != 0) return c;
            c = Double.compare(b.wfPct, a.wfPct);
            return c != 0 ? c : Integer.compare(a.spia, b.spia);
        });
        res.report = reportScanner(res, date, colpi, k, tipo, dividi);
        return res;
    }

    private static String reportScanner(RisultatoScan r, LocalDate[] date, int colpi, int k, int tipo, boolean dividi) {
        final String linea = "============================================================================";
        final String tratti = "----------------------------------------------------------------------------";
        String t = tipo == 2 ? "ambo" : (tipo == 3 ? "terno" : "quaterna");
        StringBuilder sb = new StringBuilder();
        sb.append("* SCANNER DI SPIE SUPERENALOTTO - CLASSIFICA PER VALORE AGGIUNTO DELLA SPIA\n").append(linea).append("\n");
        sb.append("Periodo: ").append(date[0]).append(" - ").append(date[date.length - 1])
                .append(" (").append(date.length).append(" estrazioni) - ").append(colpi).append(" colpi - ")
                .append(k).append(" numeri da giocare - sorte: ").append(t).append("\n");
        sb.append("Spie valutate: ").append(r.valutate).append(" su 90 (saltate ").append(r.saltate).append(" per meno di ")
                .append(MIN_CICLI_SCAN).append(" cicli completi)\n");
        if (dividi) sb.append("Test su due periodi: fino al ").append(r.split - 1).append(" / dal ").append(r.split).append("\n");
        sb.append(String.format(Locale.ROOT, "Successo di un ciclo (%s dei %d numeri nella stessa estrazione entro %d colpi): per puro caso %.1f%%",
                t, k, colpi, r.pCaso * 100));
        if (r.haBase) sb.append(String.format(Locale.ROOT, ", senza spia %.1f%% (stessi numeri scelti dopo ogni estrazione)\n", r.pBase * 100));
        else sb.append("\nBase senza spia non calcolabile: il confronto \u00E8 col puro caso.\n");
        sb.append("Ordine: scarto z dalla base senza spia nel walk-forward (i numeri di ogni ciclo sono scelti solo con i cicli\n")
                .append("precedenti), cio\u00E8 quanto la spia aggiunge rispetto a giocare gli stessi numeri senza guardarla.\n\n");
        if (r.righe.isEmpty()) {
            sb.append("Nessuna spia ha abbastanza cicli: allarga il periodo o riduci i colpi.\n");
            return sb.toString();
        }
        sb.append("CLASSIFICA (prime ").append(Math.min(RIGHE_SCAN, r.righe.size())).append(")\n").append(tratti).append("\n");
        sb.append(String.format(Locale.ROOT, "%3s %-5s %5s %8s %7s %7s %7s  %-26s %s%n", "#", "Spia", "Cicli", "WF succ.", "Base", "zB", "z2B", "Numeri da giocare", "Stato"));
        for (int i = 0; i < Math.min(RIGHE_SCAN, r.righe.size()); i++) {
            RigaScan x = r.righe.get(i);
            StringBuilder num = new StringBuilder();
            for (int j = 0; j < x.numeri.size(); j++) num.append(j > 0 ? "-" : "").append(String.format(Locale.ROOT, "%02d", x.numeri.get(j)));
            String z2 = x.due ? String.format(Locale.ROOT, "%+7.2f", x.z2B) : "   n.d.";
            String stato = x.colpiRimasti >= 0 ? "ATTIVA (" + x.colpiRimasti + " colpi)" : "";
            sb.append(String.format(Locale.ROOT, "%3d %02d    %5d %7.1f%% %6.1f%% %+7.2f %s  %-26s %s%n", i + 1, x.spia, x.cicli, x.wfPct, r.pBase * 100, x.zB, z2, num, stato));
        }
        int nA = 0, nB = 0;
        for (RigaScan x : r.righe) {
            if (x.zB >= 2) nA++;
            if (x.zB >= 2 && x.due && x.z2B >= 1.645) nB++;
        }
        sb.append("\nLETTURA ONESTA\n").append(tratti).append("\n");
        if (r.haBase) sb.append(String.format(Locale.ROOT, "Senza spia il successo \u00E8 %.1f%% contro %.1f%% del puro caso: la parte oltre il caso non dipende dalla spia.\n", r.pBase * 100, r.pCaso * 100));
        sb.append(String.format(Locale.ROOT, "Spie con z >= 2 rispetto alla base: %d su %d. Per puro caso se ne attenderebbero circa %.1f (con i cicli\n", nA, r.valutate, r.valutate * 0.02275));
        sb.append("che si sovrappongono lo z \u00E8 un po' ottimista: qualcuna in pi\u00F9 \u00E8 normale).\n");
        if (dividi) sb.append(String.format(Locale.ROOT, "Spie che reggono anche nel secondo periodo (z >= 2 e z2B >= 1,65): %d (per caso circa %.2f).\n", nB, r.valutate * 0.02275 * 0.05));
        sb.append("Provando 90 spie, qualcuna in testa c'\u00E8 per fortuna: conta se superano nettamente il caso e reggono nel secondo periodo.\n");
        sb.append("Nel SuperEnalotto ogni sestina \u00E8 indipendente: nessuna spia cambia la probabilit\u00E0 reale dell'estrazione successiva.\n");
        return sb.toString();
    }
}
