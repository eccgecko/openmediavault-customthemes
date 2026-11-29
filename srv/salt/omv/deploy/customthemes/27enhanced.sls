{% set config = salt['omv_conf.get']('conf.system.customthemes') %}
{% set level = config.enhanceddark %}

# index.html always loads theme.js; with Enhanced Dark Mode off it is empty.
customthemes_enhanced_js:
  file.managed:
    - name: /var/www/openmediavault/theme.js
    - source:
      - salt://{{ tpldir }}/files/var-www-openmediavault-theme-js.j2
    - template: jinja
    - context:
        level: {{ level | json }}
    - user: root
    - group: root
    - mode: '0644'

# theme.css is rebuilt from its template on every deploy, so this appends once.
{% if level != 'off' %}
customthemes_append_enhanced:
  cmd.run:
    - name: patchomv-customthemes-enhanced {{ level }}{% if config.customcolor %} /usr/share/omv-customthemes/colors.css /var/lib/omv-customthemes/styles-colors.css{% endif %} >> /var/www/openmediavault/theme.css
    - require:
      - file: customthemes_colors
{% if config.customcolor %}
      - file: customthemes_append_extra_styles
{% endif %}
{% endif %}
