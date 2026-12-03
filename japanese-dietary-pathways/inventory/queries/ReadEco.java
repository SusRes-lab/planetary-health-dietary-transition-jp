import java.sql.*;

class ReadEco {
    static String quoted(String value) {
        return value == null ? "" : "\"" + value.replace("\"", "\"\"") + "\"";
    }

    public static void main(String[] args) throws Exception {
        System.setProperty("derby.stream.error.file", args[0] + "/derby.log");
        try (Connection database = DriverManager.getConnection("jdbc:derby:" + args[0]);
             Statement statement = database.createStatement();
             ResultSet rows = statement.executeQuery(args[1])) {
            var metadata = rows.getMetaData();
            for (int i = 1; i <= metadata.getColumnCount(); i++) {
                System.out.print((i == 1 ? "" : ",") + quoted(metadata.getColumnLabel(i)));
            }
            System.out.println();
            while (rows.next()) {
                for (int i = 1; i <= metadata.getColumnCount(); i++) {
                    System.out.print((i == 1 ? "" : ",") + quoted(rows.getString(i)));
                }
                System.out.println();
            }
        }
    }
}
