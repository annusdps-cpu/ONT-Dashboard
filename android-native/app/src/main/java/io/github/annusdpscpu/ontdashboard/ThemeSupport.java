package io.github.annusdpscpu.ontdashboard;

import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.os.Build;
import android.view.View;
import android.view.Window;

/**
 * Keeps the Android system bars and the WebView background in step with the
 * dashboard's Auto / Dark / Light appearance setting.
 */
final class ThemeSupport {

    static final String PREFS_NAME = "ont_dashboard";
    static final String KEY_THEME = "theme_preference";

    static final String AUTO = "auto";
    static final String DARK = "dark";
    static final String LIGHT = "light";

    static final String DARK_COLOR = "#070b10";
    static final String LIGHT_COLOR = "#f4f7f9";

    private ThemeSupport() {}

    static String readPreference(Context context) {
        SharedPreferences prefs = context.getSharedPreferences(
                PREFS_NAME, Context.MODE_PRIVATE
        );
        String value = prefs.getString(KEY_THEME, AUTO);
        return DARK.equals(value) || LIGHT.equals(value) ? value : AUTO;
    }

    static String resolveTheme(Context context, String preference) {
        if (DARK.equals(preference) || LIGHT.equals(preference)) {
            return preference;
        }
        int mode = context.getResources().getConfiguration().uiMode
                & Configuration.UI_MODE_NIGHT_MASK;
        return mode == Configuration.UI_MODE_NIGHT_YES ? DARK : LIGHT;
    }

    static String colorFor(String theme) {
        return LIGHT.equals(theme) ? LIGHT_COLOR : DARK_COLOR;
    }

    static String pageColor(Context context) {
        return colorFor(resolveTheme(context, readPreference(context)));
    }

    static void applyInitial(Activity activity) {
        String preference = readPreference(activity);
        apply(activity, preference, resolveTheme(activity, preference),
                pageColor(activity));
    }

    static void apply(
            Activity activity,
            String preference,
            String theme,
            String color
    ) {
        String nextPreference = DARK.equals(preference) || LIGHT.equals(preference)
                ? preference
                : AUTO;
        String nextTheme = DARK.equals(theme) || LIGHT.equals(theme)
                ? theme
                : resolveTheme(activity, nextPreference);
        int barColor = parseColor(color, colorFor(nextTheme));

        activity.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
                .edit()
                .putString(KEY_THEME, nextPreference)
                .apply();

        Window window = activity.getWindow();
        window.setStatusBarColor(barColor);
        window.setNavigationBarColor(barColor);
        window.setBackgroundDrawable(new ColorDrawable(barColor));
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            window.setStatusBarContrastEnforced(false);
            window.setNavigationBarContrastEnforced(false);
        }

        View decor = window.getDecorView();
        int flags = decor.getSystemUiVisibility();
        flags &= ~View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            flags &= ~View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
        }
        if (LIGHT.equals(nextTheme)) {
            flags |= View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                flags |= View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
            }
        }
        decor.setSystemUiVisibility(flags);
    }

    private static int parseColor(String value, String fallback) {
        try {
            return Color.parseColor(value);
        } catch (RuntimeException exc) {
            return Color.parseColor(fallback);
        }
    }
}
