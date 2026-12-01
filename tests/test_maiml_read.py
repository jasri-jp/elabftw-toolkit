from elabftw_toolkit import maiml

DOC = """<?xml version="1.0" encoding="UTF-8"?>
<maiml xmlns="http://www.maiml.org/schemas" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" version="1.0">
  <document id="document-1">
    <uuid>7e73e70a-80ed-5759-8855-0d068b024ff1</uuid>
    <name>BL14B2_XAFS_MnSb</name>
    <owner id="JASRI"><uuid>e6</uuid><name>JASRI</name></owner>
    <date>2026-11-28T06:36:02+00:00</date>
    <parent key="benten:master_sample"><uuid>461c0be6</uuid></parent>
  </document>
  <protocol id="protocol-1"><uuid>p</uuid><name>proto</name>
    <method id="method-xafs"><uuid>m</uuid><name>XAFS</name>
      <property key="panet:technique" xsi:type="uriType"><value>http://purl.org/pan-science/PaNET/PaNET01196</value></property>
    </method>
  </protocol>
  <data id="data-1"><uuid>d</uuid><name>data</name>
    <results id="results-1"><uuid>r</uuid><name>results</name>
      <material id="mat-raw" ref="tpl-raw"><uuid>355</uuid><name>MnSb_Q1562</name>
        <property key="benten:chemical_formula" xsi:type="stringType"><description>化学式</description><value>MnSb</value></property>
        <property key="benten:molar_mass" xsi:type="floatType" units="g/mol"><value>176.698</value></property>
      </material>
      <material id="mat-pellet" ref="tpl-pellet"><uuid>d9e</uuid><name>pellet</name>
        <instanceRef id="i1" ref="mat-raw"/>
      </material>
      <condition id="cond-1" ref="tpl-cond"><uuid>c</uuid><name>condition</name>
        <property key="benten:monochromator_plane" xsi:type="stringType"><value>Si(311)</value></property>
      </condition>
      <result id="res-spec" ref="tpl-spec"><uuid>65c</uuid>
        <insertion><uri>benten:a/b.txt</uri><hash method="SHA-256">DJ6q</hash><uuid>186</uuid><format>txt</format></insertion>
        <name>MnSb</name>
        <property key="benten:mdr_doi" xsi:type="uriType"><value>https://doi.org/10.48505/nims.2650</value></property>
      </result>
    </results>
  </data>
  <eventLog id="eventlog-1"><uuid>e</uuid><name>eventLog</name>
    <log id="log-1" ref="method-xafs"><uuid>l</uuid><name>log</name>
      <trace id="trace-1" ref="program-xafs"><uuid>t</uuid><name>trace</name>
        <event id="ev-meas" ref="instr-meas"><uuid>ev</uuid>
          <property key="benten:measurement_datetime" xsi:type="stringType"><value>2017-07-31 08:41:00</value></property>
        </event>
      </trace>
    </log>
  </eventLog>
</maiml>
"""


def test_read_summarizes_document_data_and_events(tmp_path):
    r = maiml.read(DOC.encode())
    assert r["document"]["name"] == "BL14B2_XAFS_MnSb"
    assert r["document"]["owner"] == "JASRI"
    assert r["document"]["parents"] == [{"key": "benten:master_sample", "uuid": "461c0be6"}]
    assert r["methods"][0]["name"] == "XAFS"
    raw, pellet = r["materials"]
    assert raw["properties"][0] == {"key": "benten:chemical_formula", "value": "MnSb", "description": "化学式"}
    assert raw["properties"][1]["units"] == "g/mol"
    assert pellet["made_from"] == ["mat-raw"]
    assert r["conditions"][0]["properties"][0]["value"] == "Si(311)"
    assert r["results"][0]["insertions"] == [{"uri": "benten:a/b.txt", "format": "txt", "hash": "DJ6q"}]
    assert r["events"][0]["properties"][0]["value"] == "2017-07-31 08:41:00"

    p = tmp_path / "x.maiml"
    p.write_text(DOC, encoding="utf-8")
    assert maiml.read(p) == r == maiml.read(str(p))
